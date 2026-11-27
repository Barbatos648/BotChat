"""安全原语单元测试（不依赖数据库）。"""

from __future__ import annotations

import uuid

import pytest

from app.core.config import Settings
from app.core.security import (
    TokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def _settings(**overrides: object) -> Settings:
    base = {
        "_env_file": None,
        "environment": "test",
        "jwt_secret": "unit-test-secret-0123456789-abcdef",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_password_hash_roundtrip() -> None:
    password_hash = hash_password("correct-horse-battery")
    assert password_hash.startswith("$argon2id$")
    assert verify_password("correct-horse-battery", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_password_policy_rejects_short_password() -> None:
    with pytest.raises(ValueError):
        hash_password("short")


def test_access_token_roundtrip() -> None:
    settings = _settings()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    token, expires_in = create_access_token(settings, user_id=user_id, session_id=session_id)
    assert expires_in == settings.access_token_ttl_minutes * 60

    claims = decode_access_token(settings, token)
    assert claims.user_id == user_id
    assert claims.session_id == session_id


def test_access_token_rejects_tampering() -> None:
    settings = _settings()
    token, _ = create_access_token(settings, user_id=uuid.uuid4(), session_id=uuid.uuid4())
    with pytest.raises(TokenError):
        decode_access_token(_settings(jwt_secret="another-secret-0123456789-abcdef"), token)


def test_expired_access_token_raises() -> None:
    settings = _settings(access_token_ttl_minutes=-1)
    token, _ = create_access_token(settings, user_id=uuid.uuid4(), session_id=uuid.uuid4())
    with pytest.raises(TokenExpiredError):
        decode_access_token(settings, token)


def test_refresh_token_hash_is_stable_and_not_reversible() -> None:
    token = generate_refresh_token()
    assert len(token) >= 32
    digest = hash_refresh_token(token)
    assert len(digest) == 64
    assert digest == hash_refresh_token(token)
    assert token not in digest
