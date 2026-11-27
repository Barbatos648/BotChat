"""进程内领域事件总线。

模块间异步解耦的唯一通道：
- 发布者（如 messages 模块）只负责 `publish(DomainEvent(...))`；
- 订阅者（bots / notifications / moderation ...）在自己的模块内注册 handler；
- 单个 handler 失败不影响其他订阅者，也不阻塞消息主链路。

后续演进：接入 Redis Streams/PubSub 实现跨实例投递时，替换 `EventBus` 实现即可，
调用方接口（publish/subscribe）保持不变。
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from pydantic import BaseModel

logger = structlog.get_logger(__name__)


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """领域事件。payload 建议使用 Pydantic 模型，便于契约化与序列化。"""

    event_type: str
    payload: BaseModel | dict[str, Any]
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    occurred_at: datetime = field(default_factory=utcnow)


EventHandler = Callable[[DomainEvent], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        self._handlers[event_type].append(handler)
        logger.debug("event_subscribed", event_type=event_type, handler=handler.__qualname__)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> None:
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    async def publish(self, event: DomainEvent) -> None:
        handlers = list(self._handlers.get(event.event_type, ()))
        if not handlers:
            return
        for handler in handlers:
            try:
                await handler(event)
            except Exception:
                logger.exception(
                    "event_handler_failed",
                    event_type=event.event_type,
                    event_id=event.event_id,
                    handler=handler.__qualname__,
                )

    def clear(self) -> None:
        self._handlers.clear()


_event_bus = EventBus()


def get_event_bus() -> EventBus:
    return _event_bus


def reset_event_bus() -> None:
    """测试用：清空订阅者。"""
    _event_bus.clear()
