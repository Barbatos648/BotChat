"""WS 协议工具单元测试（不依赖网络/数据库）。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from app.core.config import Settings
from app.modules.realtime.protocol import (
    WSProtocolError,
    auth_ok_event,
    dump,
    error_event,
    make_event,
    parse_client_event,
    pong_event,
)
from app.modules.realtime.schemas import (
    AuthClientEvent,
    PingClientEvent,
    PongData,
    PongServerEvent,
    build_ws_contract,
)
from app.modules.users import UserOut


def _ping_frame() -> dict[str, object]:
    return {
        "v": 1,
        "id": "evt-ping-1",
        "type": "ping",
        "ts": 1767225600000,
        "data": {"nonce": "abc"},
    }


def _auth_frame(token: str) -> dict[str, object]:
    return {
        "v": 1,
        "id": "evt-auth-1",
        "type": "auth",
        "ts": 1767225600000,
        "data": {"token": token},
    }


def test_parse_client_ping() -> None:
    event = parse_client_event(_ping_frame())
    assert isinstance(event, PingClientEvent)
    assert event.data.nonce == "abc"


def test_parse_client_auth() -> None:
    event = parse_client_event(_auth_frame("token-value"))
    assert isinstance(event, AuthClientEvent)
    assert event.data.token == "token-value"


@pytest.mark.parametrize(
    "frame",
    [
        {},
        {"type": "ping"},
        {"v": 1, "id": "x", "type": "unknown.event", "ts": 1, "data": {}},
        {"v": 1, "id": "x", "type": "message.send", "ts": 1, "data": {}},
        "not-a-dict",
    ],
)
def test_invalid_frames_raise_protocol_error(frame: object) -> None:
    with pytest.raises(WSProtocolError):
        parse_client_event(frame)


def test_pong_replies_to_ping() -> None:
    ping = parse_client_event(_ping_frame())
    assert isinstance(ping, PingClientEvent)
    pong = pong_event(ping)
    assert isinstance(pong, PongServerEvent)
    assert pong.data.nonce == "abc"
    assert pong.reply_to == ping.id
    payload = dump(pong)
    assert payload["type"] == "pong"
    assert payload["v"] == 1


def test_error_event_payload_shape() -> None:
    event = error_event("RATE_LIMITED", "too many", retryable=True, retry_after_ms=1000)
    payload = dump(event)
    assert payload["type"] == "error"
    assert payload["data"]["code"] == "RATE_LIMITED"
    assert payload["data"]["retryable"] is True
    assert payload["data"]["retry_after_ms"] == 1000


def test_auth_ok_event_contains_user_and_limits() -> None:
    settings = Settings(_env_file=None, environment="test", log_json=False)
    user = UserOut(
        id=uuid.uuid4(),
        username="alice",
        display_name="Alice",
        status="active",
        created_at=datetime.now(UTC),
    )
    event = auth_ok_event(user=user, settings=settings)
    payload = dump(event)
    assert payload["type"] == "auth.ok"
    assert payload["data"]["user"]["username"] == "alice"
    assert payload["data"]["limits"]["max_message_bytes"] == settings.ws_max_message_bytes


def test_contract_schema_contains_v1_events() -> None:
    schema = build_ws_contract()
    assert schema["x-contract-version"] == 1
    definitions = schema.get("$defs", {})
    for name in (
        "AuthClientEvent",
        "MessageSendClientEvent",
        "MessageCreatedServerEvent",
        "MessageDeltaServerEvent",
        "ErrorServerEvent",
    ):
        assert name in definitions, name


def test_make_event_fills_envelope() -> None:
    event = make_event(PongServerEvent, data=PongData(nonce="n1"))
    payload = dump(event)
    assert len(payload["id"]) > 0
    assert payload["ts"] > 0
    assert payload["type"] == "pong"
