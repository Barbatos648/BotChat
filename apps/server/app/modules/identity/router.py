"""认证 HTTP 接口。

M0 已实现：注册、登录、刷新令牌、登出（用户名 + 密码，单端登录）。
接口契约由 Pydantic schema 生成，前端类型见 packages/api-client。
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.deps import AuthContextDep
from app.modules.identity.deps import IdentityServiceDep
from app.modules.identity.schemas import (
    AuthResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="注册并自动登录",
)
async def register(payload: RegisterRequest, service: IdentityServiceDep) -> AuthResponse:
    return await service.register(payload)


@router.post("/login", response_model=AuthResponse, summary="用户名密码登录")
async def login(payload: LoginRequest, service: IdentityServiceDep) -> AuthResponse:
    return await service.login(payload)


@router.post("/refresh", response_model=TokenPair, summary="刷新访问令牌（轮换 refresh token）")
async def refresh(payload: RefreshRequest, service: IdentityServiceDep) -> TokenPair:
    return await service.refresh(payload.refresh_token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="登出当前会话",
)
async def logout(service: IdentityServiceDep, auth: AuthContextDep) -> Response:
    await service.logout(auth.claims.session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
