"""Redis 基础设施。

设计取舍：Redis 是「增强能力」（跨实例广播、在线状态、限流），不是启动硬依赖。
本地没启动 Redis 时服务仍可运行，只是降级为单实例模式；就绪探针会返回 redis=false。
"""

from __future__ import annotations

import structlog
from redis.asyncio import Redis

from app.core.config import Settings

logger = structlog.get_logger(__name__)

_redis: Redis | None = None


async def init_redis(settings: Settings) -> Redis | None:
    """初始化 Redis 连接池；连接失败时降级（返回 None）。"""
    global _redis
    await close_redis()
    if not settings.redis_url:
        logger.info("redis_disabled")
        return None
    client: Redis = Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        max_connections=settings.redis_pool_size,
        socket_connect_timeout=2,
        socket_timeout=5,
    )
    try:
        await client.ping()
    except Exception as exc:
        logger.warning("redis_unavailable_degraded_mode", error=str(exc))
        await client.aclose()
        return None
    _redis = client
    logger.info("redis_initialized")
    return client


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
    _redis = None


def get_redis() -> Redis | None:
    """获取 Redis 客户端；None 表示当前进程未启用 Redis。"""
    return _redis


def require_redis() -> Redis:
    client = get_redis()
    if client is None:
        msg = "Redis 不可用：该功能需要 Redis（请检查 REDIS_URL 配置）"
        raise RuntimeError(msg)
    return client


async def check_redis() -> bool | None:
    """就绪探针：True/False；未启用时返回 None（表示不适用）。"""
    client = get_redis()
    if client is None:
        return None
    try:
        return bool(await client.ping())
    except Exception as exc:
        logger.warning("redis_check_failed", error=str(exc))
        return False
