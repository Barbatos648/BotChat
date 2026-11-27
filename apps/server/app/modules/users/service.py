"""用户资料业务用例。"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserOut, UserPublic


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = UserRepository(session)

    async def get_by_id(self, user_id: uuid.UUID) -> User:
        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise NotFoundError("用户不存在")
        return user

    async def find_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self._repo.get_by_id(user_id)

    async def find_by_username(self, username: str) -> User | None:
        return await self._repo.get_by_username(username)

    async def create_user(self, *, username: str, display_name: str | None = None) -> User:
        return await self._repo.create(
            username=username,
            display_name=display_name or username,
        )

    async def get_public(self, user_id: uuid.UUID) -> UserPublic:
        user = await self.get_by_id(user_id)
        return UserPublic.model_validate(user)

    @staticmethod
    def to_out(user: User) -> UserOut:
        return UserOut.model_validate(user)
