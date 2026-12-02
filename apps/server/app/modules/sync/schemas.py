"""增量同步对外数据结构（参与 OpenAPI 契约导出）。"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.conversations import ConversationOut
from app.modules.messages import MessageOut


class SyncConversationBatch(BaseModel):
    """一个会话的增量消息页。"""

    conversation_id: uuid.UUID
    items: list[MessageOut] = Field(default_factory=list, description="按 seq 升序的新消息")
    has_more: bool = Field(default=False, description="该会话是否还有更早未拉取的消息")
    latest_seq: int = Field(ge=0, description="会话当前最大 seq，客户端据此判断是否落后")


class SyncStateOut(BaseModel):
    """`GET /sync/state`：同步基线（会话列表 + 各会话 seq/未读 + 不透明游标）。"""

    server_time: datetime = Field(description="服务端时间（用于客户端时钟校正）")
    cursor: str = Field(description="不透明同步游标，原样回传给 /sync/after")
    conversations: list[ConversationOut]
    total: int = Field(ge=0, description="当前用户可见的会话总数")


class SyncAfterOut(BaseModel):
    """`GET /sync/after`：游标之后的增量数据。

    - `full_resync_required=True`：游标过期/无效或数据量过大，客户端应重新调用 `/sync/state`；
    - `has_more=True`：单次上限截断，客户端用返回的 `cursor` 继续循环拉取；
    - 重复回传同一游标会返回相同内容，客户端按 `(conversation_id, seq)` 去重即可。
    """

    server_time: datetime
    cursor: str = Field(description="下一次 /sync/after 应回传的新游标")
    full_resync_required: bool = Field(default=False)
    has_more: bool = Field(default=False)
    conversations: list[ConversationOut] = Field(
        default_factory=list, description="有变更（新会话/新消息/元数据变化）的会话摘要"
    )
    messages: list[SyncConversationBatch] = Field(
        default_factory=list, description="按会话分组的增量消息"
    )
