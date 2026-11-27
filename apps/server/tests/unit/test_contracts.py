"""契约导出测试：保证 OpenAPI 与 WS Schema 可生成且包含关键约定。"""

from __future__ import annotations

import json
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.modules.realtime.schemas import (
    CLIENT_EVENT_MODELS,
    SERVER_EVENT_MODELS,
    build_ws_contract,
)
from app.scripts.export_contracts import export_contracts

SERVER_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture
def contracts_dir() -> Iterator[Path]:
    """在工程 .cache 下生成契约，避免依赖系统临时目录。"""
    directory = SERVER_DIR / ".cache" / f"contracts-test-{uuid.uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_export_writes_both_contracts(contracts_dir: Path) -> None:
    paths = export_contracts(contracts_dir)
    names = {path.name for path in paths}
    assert names == {"openapi.json", "ws-events.v1.json"}
    for path in paths:
        assert path.exists()
        json.loads(path.read_text(encoding="utf-8"))  # 必须是合法 JSON


def test_openapi_contains_v1_routes(contracts_dir: Path) -> None:
    export_contracts(contracts_dir)
    openapi = json.loads((contracts_dir / "openapi.json").read_text(encoding="utf-8"))
    paths = openapi["paths"]
    assert "/healthz" in paths
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/refresh" in paths
    assert "/api/v1/auth/logout" in paths
    assert "/api/v1/me" in paths
    assert openapi["components"]["schemas"]["UserOut"]


def test_ws_contract_covers_all_registered_events() -> None:
    schema = build_ws_contract()
    definitions = schema["$defs"]
    expected = {model.__name__ for model in (*CLIENT_EVENT_MODELS, *SERVER_EVENT_MODELS)}
    assert expected <= set(definitions)
    assert schema["x-contract-version"] == 1

    # 每个事件必须有强类型 data 结构（不能是裸 object）
    for name in expected:
        definition = definitions[name]
        assert definition.get("properties", {}).get("data"), name
