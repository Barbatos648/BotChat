"""异步任务队列抽象。

首版（M0/M1）使用进程内实现，不引入额外中间件；
M3 需要独立扩容时替换为 ARQ/Taskiq 实现，调用方接口保持不变。

典型任务：Bot/AI 回复生成、知识库索引、通知发送。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Protocol, runtime_checkable

import structlog

logger = structlog.get_logger(__name__)

TaskHandler = Callable[[Mapping[str, Any]], Awaitable[None]]


@runtime_checkable
class TaskQueue(Protocol):
    async def enqueue(self, task_name: str, payload: Mapping[str, Any]) -> None: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class InlineTaskQueue:
    """进程内任务队列：asyncio 后台任务 + 并发上限。

    仅适合开发与单机小规模场景；进程重启会丢失未完成任务（这是首版可接受的取舍）。
    """

    def __init__(self, *, max_concurrency: int = 4) -> None:
        self._handlers: dict[str, TaskHandler] = {}
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._pending: set[asyncio.Task[None]] = set()
        self._closed = False

    def register(self, task_name: str, handler: TaskHandler) -> None:
        self._handlers[task_name] = handler

    async def enqueue(self, task_name: str, payload: Mapping[str, Any]) -> None:
        handler = self._handlers.get(task_name)
        if handler is None:
            msg = f"未注册的任务类型: {task_name}"
            raise KeyError(msg)
        if self._closed:
            logger.warning("task_enqueue_after_close", task=task_name)
            return
        task = asyncio.create_task(self._run(task_name, handler, payload), name=task_name)
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _run(
        self,
        task_name: str,
        handler: TaskHandler,
        payload: Mapping[str, Any],
    ) -> None:
        async with self._semaphore:
            try:
                await handler(payload)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("task_failed", task=task_name)

    async def start(self) -> None:
        self._closed = False

    async def stop(self) -> None:
        self._closed = True
        if not self._pending:
            return
        for task in list(self._pending):
            task.cancel()
        await asyncio.gather(*self._pending, return_exceptions=True)
        self._pending.clear()
