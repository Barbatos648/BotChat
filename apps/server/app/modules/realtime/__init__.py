"""实时通信模块：WS 事件契约、连接注册表、领域事件桥、网关。"""

from app.modules.realtime.dispatcher import (
    register_event_handlers,
    unregister_event_handlers,
)
from app.modules.realtime.gateway import handle_connection
from app.modules.realtime.manager import (
    Connection,
    ConnectionManager,
    get_connection_manager,
)
from app.modules.realtime.schemas import build_ws_contract

__all__ = [
    "Connection",
    "ConnectionManager",
    "build_ws_contract",
    "get_connection_manager",
    "handle_connection",
    "register_event_handlers",
    "unregister_event_handlers",
]
