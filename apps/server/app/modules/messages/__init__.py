"""消息模块（M0 仅模型；M1 实现 service/router）。

TODO(M1-MSG): 实现发送/seq 分配/幂等/历史分页/已读与领域事件。
任务清单见仓库根目录 TODO.md 的「M1-MSG · messages 消息模块」。
"""

from app.modules.messages.models import Message

__all__ = ["Message"]
