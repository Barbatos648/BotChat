"""结构化日志与请求上下文。

约定：
- 所有日志走 structlog（JSON 输出），便于后续接入日志采集；
- 每个 HTTP 请求绑定 `request_id`，跨模块日志自动携带；
- 客户端返回 `X-Request-ID`，便于用户报障时定位。
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.config import Settings

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """当前请求的 request_id（非请求上下文返回 None）。"""
    return _request_id_var.get()


def configure_logging(settings: Settings) -> None:
    """配置 stdlib logging 与 structlog。重复调用是幂等的（测试常用）。"""
    logging.basicConfig(
        level=settings.log_level_int,
        format="%(message)s",
        force=True,
    )

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
    ]
    if not settings.log_json:
        renderer: structlog.types.Processor = structlog.dev.ConsoleRenderer(colors=False)
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[*shared_processors, structlog.processors.format_exc_info, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(settings.log_level_int),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """获取绑定 logger，自动带上 request_id。"""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    rid = _request_id_var.get()
    if rid:
        return logger.bind(request_id=rid)
    return logger


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个请求生成/透传 request_id，并写入响应头与日志上下文。"""

    def __init__(self, app: ASGIApp, *, header_name: str = "X-Request-ID") -> None:
        super().__init__(app)
        self.header_name = header_name

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming = request.headers.get(self.header_name)
        request_id = incoming if incoming and len(incoming) <= 64 else uuid.uuid4().hex
        token = _request_id_var.set(request_id)
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
            _request_id_var.reset(token)
        response.headers[self.header_name] = request_id
        return response
