"""增量同步模块（M1-SYNC）。

职责：会话级增量游标与离线补拉（`/sync/state` + `/sync/after`）。

对外只暴露本文件导出的名字；其他模块请 `from app.modules.sync import ...`，
不要直接 import 本包的 models/repository/service 子模块（架构守卫测试会拦）。
"""

from app.modules.sync.cursor import SyncCursor, SyncCursorError, decode_cursor, encode_cursor
from app.modules.sync.schemas import (
    SyncAfterOut,
    SyncConversationBatch,
    SyncStateOut,
)
from app.modules.sync.service import SyncService

__all__ = [
    "SyncAfterOut",
    "SyncConversationBatch",
    "SyncCursor",
    "SyncCursorError",
    "SyncService",
    "SyncStateOut",
    "decode_cursor",
    "encode_cursor",
]
