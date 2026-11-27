"""Principal 统一主体抽象。

会话成员与消息发送者都可能是 user / bot / system；为了让 IM 与 AI 共享同一套
会话、消息、投递、已读逻辑，这里用统一主体模型表达，并通过注册表解耦模块依赖：

    users 模块注册 "user" provider
    bots  模块注册 "bot" provider
    conversations / messages 只依赖本模块 `resolve()`，不 import 具体业务模块

因此不会出现 `conversations <-> bots` 循环依赖；未来新增 agent / integration 等主体
也无需改动会话与消息模块。
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

PrincipalType = Literal["user", "bot", "system"]

_PRINCIPAL_TYPES: frozenset[str] = frozenset({"user", "bot", "system"})


@dataclass(frozen=True, slots=True)
class PrincipalInfo:
    """主体的展示信息（用于消息渲染、成员列表）。"""

    type: PrincipalType
    id: uuid.UUID
    display_name: str
    avatar_url: str | None = None


@runtime_checkable
class PrincipalProvider(Protocol):
    """某一类主体的解析器，由对应业务模块注册。"""

    principal_type: PrincipalType

    async def resolve(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, PrincipalInfo]: ...

    async def exists(self, principal_id: uuid.UUID) -> bool: ...


class PrincipalRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, PrincipalProvider] = {}

    def register(self, provider: PrincipalProvider) -> None:
        if provider.principal_type in self._providers:
            msg = f"Principal provider 重复注册: {provider.principal_type}"
            raise ValueError(msg)
        self._providers[provider.principal_type] = provider

    def unregister_all(self) -> None:
        self._providers.clear()

    def get(self, principal_type: str) -> PrincipalProvider:
        self._validate_type(principal_type)
        provider = self._providers.get(principal_type)
        if provider is None:
            msg = f"未注册的 Principal 类型: {principal_type}"
            raise LookupError(msg)
        return provider

    async def resolve_many(
        self,
        principal_type: str,
        ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, PrincipalInfo]:
        if not ids:
            return {}
        return await self.get(principal_type).resolve(ids)

    async def resolve_one(
        self, principal_type: str, principal_id: uuid.UUID
    ) -> PrincipalInfo | None:
        resolved = await self.resolve_many(principal_type, [principal_id])
        return resolved.get(principal_id)

    async def exists(self, principal_type: str, principal_id: uuid.UUID) -> bool:
        self._validate_type(principal_type)
        provider = self._providers.get(principal_type)
        if provider is None:
            # 未注册的类型（如 system）视为存在但不做资料解析
            return principal_type == "system"
        return await provider.exists(principal_id)

    @staticmethod
    def _validate_type(principal_type: str) -> None:
        if principal_type not in _PRINCIPAL_TYPES:
            msg = f"未知的主体类型: {principal_type}"
            raise ValueError(msg)


_registry = PrincipalRegistry()


def get_principal_registry() -> PrincipalRegistry:
    return _registry


def reset_principal_registry() -> None:
    """测试用。"""
    _registry.unregister_all()
