"""对象存储抽象（附件能力 M3 使用，M0 先定义接口与本地实现）。

生产切 S3/MinIO 时只替换实现，业务代码依赖 `StorageProvider` 接口。
"""

from __future__ import annotations

import asyncio
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class StoredObject:
    key: str
    size: int
    content_type: str


@runtime_checkable
class StorageProvider(Protocol):
    async def save(self, key: str, data: bytes, *, content_type: str) -> StoredObject: ...

    async def read(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...

    async def exists(self, key: str) -> bool: ...


class LocalDiskStorage:
    """本地磁盘实现：开发环境 / 单机部署使用。"""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        candidate = (self._root / key).resolve()
        root = self._root.resolve()
        if root not in candidate.parents and candidate != root:
            msg = "非法的存储 key（路径穿越）"
            raise ValueError(msg)
        return candidate

    async def save(self, key: str, data: bytes, *, content_type: str) -> StoredObject:
        path = self._resolve(key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await asyncio.to_thread(_write)
        return StoredObject(key=key, size=len(data), content_type=content_type)

    async def read(self, key: str) -> bytes:
        return await asyncio.to_thread(self._resolve(key).read_bytes)

    async def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.is_file():
            await asyncio.to_thread(path.unlink)
        elif path.is_dir():
            await asyncio.to_thread(shutil.rmtree, path)

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._resolve(key).exists)
