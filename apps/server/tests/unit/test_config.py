"""配置单元测试：生产环境必须显式配置密钥、CORS 解析等。"""

from __future__ import annotations

import pytest

from app.core.config import Settings


def test_production_requires_explicit_jwt_secret() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="prod")


def test_cors_origins_accepts_comma_separated_string() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        cors_origins="http://a.local,http://b.local",  # type: ignore[arg-type]
    )
    assert settings.cors_origins == ["http://a.local", "http://b.local"]


@pytest.mark.parametrize("raw", ["", " ", "off", "none", "false", "disabled", "DISABLED"])
def test_disabled_redis_url_means_none(raw: str) -> None:
    settings = Settings(_env_file=None, environment="test", redis_url=raw)
    assert settings.redis_url is None


def test_real_redis_url_is_kept() -> None:
    settings = Settings(_env_file=None, environment="test", redis_url="redis://127.0.0.1:6379/0")
    assert settings.redis_url == "redis://127.0.0.1:6379/0"


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="test", log_level="LOUD")
