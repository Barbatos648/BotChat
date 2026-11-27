"""安全原语：密码哈希（Argon2id）、JWT、刷新令牌。

约定：
- 密码只存 Argon2id 哈希；
- access token 为短时 JWT（默认 15 分钟），携带 `sub`（用户）与 `sid`（登录会话）；
- refresh token 为不透明随机串，只存 SHA-256 哈希，DB 泄露也无法直接复用；
- refresh token 每次刷新都轮换（旧值立即失效）。
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings

_MIN_PASSWORD_LENGTH: Final[int] = 8
_MAX_PASSWORD_LENGTH: Final[int] = 128

_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=4)


def validate_password_strength(password: str) -> str:
    """基础密码规则：长度约束。返回原密码，供链式调用。"""
    if len(password) < _MIN_PASSWORD_LENGTH:
        msg = f"密码至少需要 {_MIN_PASSWORD_LENGTH} 位"
        raise ValueError(msg)
    if len(password) > _MAX_PASSWORD_LENGTH:
        msg = f"密码不能超过 {_MAX_PASSWORD_LENGTH} 位"
        raise ValueError(msg)
    return password


def hash_password(password: str) -> str:
    return _hasher.hash(validate_password_strength(password))


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bool(_hasher.verify(password_hash, password))
    except (VerificationError, InvalidHashError, ValueError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return bool(_hasher.check_needs_rehash(password_hash))
    except (InvalidHashError, ValueError):
        return True


class TokenError(Exception):
    """JWT 校验失败。"""


class TokenExpiredError(TokenError):
    """JWT 已过期（客户端可静默刷新后重试）。"""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    jti: str
    issued_at: datetime
    expires_at: datetime


def create_access_token(
    settings: Settings,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> tuple[str, int]:
    """签发 access token，返回 (token, expires_in_seconds)。"""
    now = datetime.now(UTC)
    expires_in = settings.access_token_ttl_minutes * 60
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "typ": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(settings: Settings, token: str) -> AccessTokenClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub", "sid"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError("access token 已过期") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("access token 无效") from exc

    if payload.get("typ") != "access":
        raise TokenError("token 类型不正确")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
        session_id = uuid.UUID(str(payload["sid"]))
        issued_at = datetime.fromtimestamp(int(payload["iat"]), tz=UTC)
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    except (KeyError, ValueError, TypeError) as exc:
        raise TokenError("access token 载荷不完整") from exc

    return AccessTokenClaims(
        user_id=user_id,
        session_id=session_id,
        jti=str(payload.get("jti", "")),
        issued_at=issued_at,
        expires_at=expires_at,
    )


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def utcnow() -> datetime:
    return datetime.now(UTC)


def refresh_token_expiry(settings: Settings) -> datetime:
    return utcnow() + timedelta(days=settings.refresh_token_ttl_days)
