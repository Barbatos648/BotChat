"""增量同步游标编解码（不透明、URL-safe）。

游标结构（v1，客户端不解析、只原样回传）：

    {"v": 1, "t": <server_time_ms>, "c": {"<conversation_id>": <last_seq>}}

- `t`：服务端下发游标的时间，用于判断游标是否过期、以及会话元数据是否变化；
- `c`：每个会话已完整同步到的 `seq`（客户端本地 `synced_seq`）。

设计取舍：游标内联每个会话的 seq，避免在服务端保存同步会话状态（无状态、可水平扩展）；
会话数量上限由 `SYNC_MAX_CONVERSATIONS` 控制，超过时要求客户端全量重建。
"""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

#: 游标格式版本（结构变化时递增）
CURSOR_VERSION = 1
#: 游标最大长度（字符）：防止恶意超长 cursor 消耗 CPU/内存
MAX_CURSOR_BYTES = 64 * 1024


class SyncCursorError(ValueError):
    """同步游标格式无效（由 service 转成 422 VALIDATION_ERROR）。"""


@dataclass(frozen=True, slots=True)
class SyncCursor:
    issued_at: datetime
    cursors: dict[uuid.UUID, int]


def encode_cursor(*, issued_at: datetime, cursors: dict[uuid.UUID, int]) -> str:
    """把服务端时间 + 各会话 seq 编码成不透明游标（base64url，无 padding）。"""
    payload = {
        "v": CURSOR_VERSION,
        "t": int(issued_at.timestamp() * 1000),
        "c": {str(conversation_id): int(seq) for conversation_id, seq in cursors.items()},
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(raw: str) -> SyncCursor:
    """解析客户端回传的游标；格式/版本/内容不合法时抛 `SyncCursorError`。"""
    if not raw:
        raise SyncCursorError("同步游标为空")
    if len(raw.encode("utf-8")) > MAX_CURSOR_BYTES:
        raise SyncCursorError("同步游标过长")
    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
        raise SyncCursorError("同步游标格式无效") from exc
    if not isinstance(payload, dict) or payload.get("v") != CURSOR_VERSION:
        raise SyncCursorError("同步游标版本不支持")
    issued_ms = payload.get("t")
    raw_cursors = payload.get("c")
    if not isinstance(issued_ms, int) or issued_ms < 0:
        raise SyncCursorError("同步游标时间无效")
    if not isinstance(raw_cursors, dict):
        raise SyncCursorError("同步游标内容无效")
    cursors: dict[uuid.UUID, int] = {}
    for key, value in raw_cursors.items():
        if not isinstance(key, str) or not isinstance(value, int) or value < 0:
            raise SyncCursorError("同步游标内容无效")
        try:
            cursors[uuid.UUID(key)] = value
        except ValueError as exc:
            raise SyncCursorError("同步游标会话 ID 无效") from exc
    issued_at = datetime.fromtimestamp(issued_ms / 1000, tz=UTC)
    return SyncCursor(issued_at=issued_at, cursors=cursors)
