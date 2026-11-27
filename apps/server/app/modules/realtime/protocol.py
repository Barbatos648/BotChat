"""WS 协议工具：信封构造、客户端事件解析、错误事件。

网关与测试都通过这里构造/解析，避免各处手拼 JSON。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, TypeAdapter, ValidationError

from app.core.config import Settings
from app.core.errors import ErrorCode, error_payload
from app.modules.realtime.schemas import (
    AuthOkData,
    AuthOkServerEvent,
    ClientEventV1,
    ErrorServerEvent,
    MessageObject,
    PingClientEvent,
    PongData,
    PongServerEvent,
    TextContent,
    WSErrorData,
    WSLimits,
)
from app.modules.users import UserOut

WS_CLOSE_PROTOCOL_ERROR = 4400
WS_CLOSE_AUTH_TIMEOUT = 4401
WS_CLOSE_AUTH_FAILED = 4403
WS_CLOSE_SLOW_CONSUMER = 4408

_client_event_adapter: TypeAdapter[Any] = TypeAdapter(ClientEventV1)


class WSProtocolError(Exception):
    """客户端发来的帧不是合法 v1 事件。"""

    def __init__(
        self,
        message: str = "协议帧不合法",
        *,
        code: str = ErrorCode.VALIDATION_ERROR,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def parse_client_event(raw: Any) -> ClientEventV1:
    """解析并校验客户端事件；失败抛 `WSProtocolError`。"""
    if not isinstance(raw, dict):
        raise WSProtocolError("协议帧必须是 JSON 对象")
    try:
        return _client_event_adapter.validate_python(raw)
    except ValidationError as exc:
        raise WSProtocolError("事件字段不合法") from exc


def make_event[T: BaseModel](
    event_cls: type[T],
    data: BaseModel,
    *,
    reply_to: str | None = None,
) -> T:
    """构造服务端事件模型实例（id / ts / type 自动填充）。"""
    event_type = event_cls.model_fields["type"].default
    payload = {
        "id": uuid.uuid4().hex,
        "ts": now_ms(),
        "type": event_type,
        "data": data,
        "reply_to": reply_to,
    }
    return event_cls.model_validate(payload)


def error_event(
    code: str,
    message: str,
    *,
    retryable: bool = False,
    retry_after_ms: int | None = None,
    detail: dict[str, Any] | None = None,
    reply_to: str | None = None,
) -> ErrorServerEvent:
    return make_event(
        ErrorServerEvent,
        WSErrorData(
            code=code,
            message=message,
            retryable=retryable,
            retry_after_ms=retry_after_ms,
            detail=detail,
        ),
        reply_to=reply_to,
    )


def auth_ok_event(*, user: UserOut, settings: Settings) -> AuthOkServerEvent:
    return make_event(
        AuthOkServerEvent,
        AuthOkData(
            user=user,
            server_time=datetime.now(UTC),
            limits=WSLimits(
                max_message_bytes=settings.ws_max_message_bytes,
                ws_outbox=256,
            ),
        ),
    )


def pong_event(event: PingClientEvent) -> PongServerEvent:
    return make_event(PongServerEvent, PongData(nonce=event.data.nonce), reply_to=event.id)


def dump(event: BaseModel) -> dict[str, Any]:
    """序列化为可直接 send_json 的 dict。"""
    return event.model_dump(mode="json")


def build_message_object_text(
    *,
    message_id: uuid.UUID,
    conversation_id: uuid.UUID,
    seq: int,
    created_at: datetime,
    sender_type: str,
    sender_id: uuid.UUID,
    display_name: str,
    avatar_url: str | None,
    text: str,
    client_msg_id: str | None = None,
) -> MessageObject:
    """供 M1 消息服务复用：把持久化消息转成 WS 事件对象。"""
    return MessageObject(
        id=message_id,
        conversation_id=conversation_id,
        seq=seq,
        sender={
            "type": sender_type,
            "id": sender_id,
            "display_name": display_name,
            "avatar_url": avatar_url,
        },
        kind="text",
        content=TextContent(text=text),
        client_msg_id=client_msg_id,
        created_at=created_at,
    )


__all__ = [
    "WS_CLOSE_AUTH_FAILED",
    "WS_CLOSE_AUTH_TIMEOUT",
    "WS_CLOSE_PROTOCOL_ERROR",
    "WS_CLOSE_SLOW_CONSUMER",
    "WSProtocolError",
    "auth_ok_event",
    "build_message_object_text",
    "dump",
    "error_event",
    "error_payload",
    "make_event",
    "now_ms",
    "parse_client_event",
    "pong_event",
]
