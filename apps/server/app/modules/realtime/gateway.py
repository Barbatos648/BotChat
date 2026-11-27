"""WS 网关：握手鉴权 → 注册连接 → 事件循环。

M0 已实现：首帧 auth、auth.ok、心跳 ping/pong、错误事件、连接注册/注销。
M1 实现：message.send / message.read / typing.* 的业务分支与投递。

TODO(M1-RT): 按仓库根目录 TODO.md 的「M1-RT · realtime 业务事件」实现业务分支、
投递与错误码，并同步更新 WS 契约。
"""

from __future__ import annotations

import asyncio
import contextlib

import structlog
from fastapi import WebSocket, WebSocketDisconnect

from app.core.config import Settings
from app.core.db import session_scope
from app.core.errors import AppError, ErrorCode
from app.core.security import TokenError, decode_access_token
from app.modules.identity import IdentityService
from app.modules.realtime.manager import Connection, get_connection_manager
from app.modules.realtime.protocol import (
    WS_CLOSE_AUTH_FAILED,
    WS_CLOSE_AUTH_TIMEOUT,
    WS_CLOSE_PROTOCOL_ERROR,
    WSProtocolError,
    auth_ok_event,
    dump,
    error_event,
    parse_client_event,
    pong_event,
)
from app.modules.realtime.schemas import AuthClientEvent, PingClientEvent
from app.modules.users import UserOut, UserService

logger = structlog.get_logger(__name__)


async def _close(websocket: WebSocket, code: int, reason: str) -> None:
    with contextlib.suppress(RuntimeError):  # 连接已关闭
        await websocket.close(code=code, reason=reason)


async def _load_authenticated_user(settings: Settings, token: str) -> UserOut:
    """校验 token 与登录会话，并加载用户资料（跨模块只走 service）。"""
    claims = decode_access_token(settings, token)
    async with session_scope() as session:
        await IdentityService(session, settings).ensure_active_session(claims.session_id)
        user = await UserService(session).find_by_id(claims.user_id)
        if user is None or user.status != "active":
            msg = "用户不存在或已被禁用"
            raise AppError(ErrorCode.UNAUTHORIZED, msg, status_code=401)
        return UserOut.model_validate(user)


async def handle_connection(websocket: WebSocket, settings: Settings) -> None:
    """处理一条 WS 连接的完整生命周期（由 api/ws.py 调用）。"""
    await websocket.accept()
    manager = get_connection_manager()

    # ---------------- 1. 握手：5 秒内必须发 auth ----------------
    try:
        raw = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=settings.ws_handshake_timeout_seconds,
        )
    except TimeoutError:
        logger.info("ws_auth_timeout")
        await _close(websocket, WS_CLOSE_AUTH_TIMEOUT, "auth timeout")
        return
    except WebSocketDisconnect:
        return
    except RuntimeError:
        return

    try:
        event = parse_client_event(raw)
    except WSProtocolError as exc:
        await _safe_send(websocket, dump(error_event(exc.code, exc.message)))
        await _close(websocket, WS_CLOSE_PROTOCOL_ERROR, "invalid frame")
        return

    if not isinstance(event, AuthClientEvent):
        await _safe_send(
            websocket,
            dump(error_event(ErrorCode.UNAUTHORIZED, "首帧必须是 auth 事件")),
        )
        await _close(websocket, WS_CLOSE_AUTH_FAILED, "auth required")
        return

    # ---------------- 2. 鉴权 ----------------
    try:
        user = await _load_authenticated_user(settings, event.data.token)
    except TokenError as exc:
        await _safe_send(
            websocket,
            dump(
                error_event(
                    ErrorCode.UNAUTHORIZED,
                    str(exc),
                    retryable=True,
                    reply_to=event.id,
                )
            ),
        )
        await _close(websocket, WS_CLOSE_AUTH_FAILED, "invalid token")
        return
    except AppError as exc:
        await _safe_send(
            websocket,
            dump(error_event(exc.code, exc.message, reply_to=event.id)),
        )
        await _close(websocket, WS_CLOSE_AUTH_FAILED, "auth failed")
        return
    except Exception:
        logger.exception("ws_auth_unexpected_error")
        await _safe_send(
            websocket,
            dump(error_event(ErrorCode.INTERNAL_ERROR, "服务内部错误")),
        )
        await _close(websocket, WS_CLOSE_AUTH_FAILED, "auth failed")
        return

    connection = Connection(websocket=websocket, user_id=user.id)
    manager.register(connection)

    # ---------------- 3. 事件循环 ----------------
    try:
        await connection.send_json(dump(auth_ok_event(user=user, settings=settings)))
        while True:
            raw = await websocket.receive_json()
            await _dispatch(connection, raw, settings)
    except WebSocketDisconnect:
        logger.info("ws_client_disconnected", user_id=str(user.id))
    except RuntimeError:
        pass
    except Exception:
        logger.exception("ws_loop_error", user_id=str(user.id))
    finally:
        manager.unregister(connection)


async def _safe_send(websocket: WebSocket, payload: dict[str, object]) -> None:
    with contextlib.suppress(Exception):
        await websocket.send_json(payload)


async def _dispatch(connection: Connection, raw: object, settings: Settings) -> None:
    """单帧分发：M0 仅处理心跳；业务事件返回明确的 NOT_IMPLEMENTED。"""
    try:
        event = parse_client_event(raw)
    except WSProtocolError as exc:
        await connection.send_json(dump(error_event(exc.code, exc.message)))
        return

    if isinstance(event, PingClientEvent):
        await connection.send_json(dump(pong_event(event)))
        return

    # 其他业务事件在 M1/M2 实现；先返回明确错误，避免客户端静默等待
    await connection.send_json(
        dump(
            error_event(
                ErrorCode.NOT_IMPLEMENTED,
                f"事件 {event.type} 将在后续里程碑实现",
                reply_to=event.id,
            )
        )
    )


__all__ = ["handle_connection"]
