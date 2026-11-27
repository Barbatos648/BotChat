"""用户模块的 Principal provider（供会话/消息模块统一解析主体信息）。"""

from __future__ import annotations

import uuid

from app.core.db import session_scope
from app.core.principals import PrincipalInfo, PrincipalType
from app.modules.users.repository import UserRepository


class UserPrincipalProvider:
    """把 User 解析为统一 PrincipalInfo。"""

    principal_type: PrincipalType = "user"

    async def resolve(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, PrincipalInfo]:
        if not ids:
            return {}
        async with session_scope() as session:
            users = await UserRepository(session).list_by_ids(ids)
        return {
            user.id: PrincipalInfo(
                type="user",
                id=user.id,
                display_name=user.display_name,
                avatar_url=user.avatar_url,
            )
            for user in users
        }

    async def exists(self, principal_id: uuid.UUID) -> bool:
        async with session_scope() as session:
            return await UserRepository(session).get_by_id(principal_id) is not None


__all__ = ["UserPrincipalProvider"]
