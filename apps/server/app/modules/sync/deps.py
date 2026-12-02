"""FastAPI 依赖装配（增量同步域）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.modules.sync.service import SyncService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_sync_service(session: SessionDep, settings: SettingsDep) -> SyncService:
    return SyncService(session, settings)


SyncServiceDep = Annotated[SyncService, Depends(get_sync_service)]
