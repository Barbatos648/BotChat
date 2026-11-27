"""WS 连接注册表。

M0：单实例内存注册表（一个用户可能有多个连接，单端登录时通常只有一个）。
M1+：接入 Redis 后，跨实例投递通过 pub/sub 完成，本接口保持不变。
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any

import structlog
from fastapi import WebSocket

logger = structlog.get_logger(__name__)


@dataclass(eq=False)
class Connection:
    websocket: WebSocket
    user_id: uuid.UUID
    connection_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    _send_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def send_json(self, payload: dict[str, Any]) -> None:
        """串行化同一连接的写操作（WebSocket 不支持并发写）。"""
        async with self._send_lock:
            await self.websocket.send_json(payload)


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, set[Connection]] = {}

    def register(self, connection: Connection) -> None:
        self._connections.setdefault(connection.user_id, set()).add(connection)
        logger.info(
            "ws_connected",
            user_id=str(connection.user_id),
            connection_id=connection.connection_id,
            online_users=len(self._connections),
        )

    def unregister(self, connection: Connection) -> None:
        connections = self._connections.get(connection.user_id)
        if connections is None:
            return
        connections.discard(connection)
        if not connections:
            self._connections.pop(connection.user_id, None)
        logger.info(
            "ws_disconnected",
            user_id=str(connection.user_id),
            connection_id=connection.connection_id,
            online_users=len(self._connections),
        )

    async def send_to_user(self, user_id: uuid.UUID, payload: dict[str, Any]) -> int:
        """给某用户的所有连接投递事件，返回成功连接数。"""
        connections = list(self._connections.get(user_id, ()))
        delivered = 0
        for connection in connections:
            try:
                await connection.send_json(payload)
                delivered += 1
            except Exception:
                logger.warning(
                    "ws_send_failed",
                    user_id=str(user_id),
                    connection_id=connection.connection_id,
                )
                self.unregister(connection)
        return delivered

    def is_online(self, user_id: uuid.UUID) -> bool:
        return bool(self._connections.get(user_id))

    @property
    def online_user_count(self) -> int:
        return len(self._connections)

    @property
    def connection_count(self) -> int:
        return sum(len(items) for items in self._connections.values())

    def clear(self) -> None:
        self._connections.clear()


_manager = ConnectionManager()


def get_connection_manager() -> ConnectionManager:
    return _manager
