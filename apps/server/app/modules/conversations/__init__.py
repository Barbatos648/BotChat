"""会话模块（M0 仅模型；M1 实现 service/router）。

TODO(M1-CONV): 实现 repository/service/router、会话列表与未读聚合。
任务清单见仓库根目录 TODO.md 的「M1-CONV · conversations 会话模块」。
"""

from app.modules.conversations.models import Conversation, ConversationMember

__all__ = ["Conversation", "ConversationMember"]
