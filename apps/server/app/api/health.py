"""健康检查：存活探针与就绪探针（供本地脚本 / 容器编排使用）。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.db import check_database
from app.core.redis import check_redis

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="存活探针")
async def healthz(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    return {
        "status": "ok",
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get("/healthz/ready", summary="就绪探针（数据库/Redis）")
async def readiness(settings: Annotated[Settings, Depends(get_settings)]) -> JSONResponse:
    database_ok = await check_database()
    redis_ok = await check_redis()
    ready = database_ok and redis_ok is not False
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "degraded",
            "checks": {
                "database": database_ok,
                "redis": redis_ok,  # None 表示未启用（不阻塞就绪）
            },
            "environment": settings.environment,
        },
    )
