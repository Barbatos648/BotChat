"""增量同步 HTTP 接口（M1-SYNC-2 / M1-SYNC-3）。

- `GET /sync/state`  同步基线：会话列表 + 各会话 last_seq/last_read_seq/unread + 游标
- `GET /sync/after`  游标之后的会话变更与消息（分页上限保护 + 游标过期全量重建）

游标是不透明字符串，客户端只原样回传；重复回传同一游标返回相同内容，客户端按
`(conversation_id, seq)` 去重即可保证不丢不重。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUserDep
from app.modules.sync.deps import SyncServiceDep
from app.modules.sync.schemas import SyncAfterOut, SyncStateOut

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get(
    "/state",
    response_model=SyncStateOut,
    summary="同步基线：会话列表 + 各会话 seq/未读 + 游标",
)
async def sync_state(user: CurrentUserDep, service: SyncServiceDep) -> SyncStateOut:
    return await service.state(user=user)


@router.get(
    "/after",
    response_model=SyncAfterOut,
    summary="增量补拉：游标之后的新消息与会话变更",
)
async def sync_after(
    user: CurrentUserDep,
    service: SyncServiceDep,
    cursor: Annotated[
        str,
        Query(
            min_length=1,
            max_length=64 * 1024,
            description="不透明同步游标：由 /sync/state 或上一次 /sync/after 返回",
        ),
    ],
    limit: Annotated[
        int | None,
        Query(
            ge=1,
            le=100,
            description="每个会话最多补拉的消息数（默认取服务端配置）",
        ),
    ] = None,
) -> SyncAfterOut:
    return await service.after(user=user, raw_cursor=cursor, limit=limit)
