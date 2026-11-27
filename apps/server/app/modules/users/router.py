"""用户资料 HTTP 接口。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUserDep
from app.modules.users import UserOut

router = APIRouter(tags=["users"])


@router.get("/me", response_model=UserOut, summary="当前登录用户")
async def get_me(user: CurrentUserDep) -> UserOut:
    return UserOut.model_validate(user)
