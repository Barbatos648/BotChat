"""WebSocket 入口（/ws）。

只做协议升级与依赖获取，真正的连接生命周期在 realtime 模块的 gateway 中。
"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket

from app.core.config import Settings
from app.modules.realtime import handle_connection

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    settings: Settings = websocket.app.state.settings
    await handle_connection(websocket, settings)
