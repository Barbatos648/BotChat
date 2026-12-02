"""增量同步模块集成测试（M1-SYNC 验收）。

覆盖：
- `state` 基线：会话 `last_seq` / `last_read_seq` / `unread` / `server_time` / 游标；
- `after` 增量：断线期间的新消息补拉、重复游标幂等、新会话出现、已读对齐；
- 分页上限：`limit` 截断后 `has_more=True`，循环拉取**不丢不重**；
- 游标过期 / 非法：`full_resync_required` / 422；
- 鉴权与跨用户隔离（游标不能越权访问别人的会话）。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.modules.sync.cursor import encode_cursor

API = "/api/v1"
PASSWORD = "password123"


def _envelope(recipient_ids: list[str], *, marker: str = "cipher") -> dict[str, Any]:
    """构造一个"看起来像密文"的信封；服务端只做结构校验，无法解开。"""
    return {
        "v": 1,
        "alg": "P256-ECDH-HKDF-SHA256+A256GCM",
        "body": {"iv": "aXYtMDAwMDAwMDA=", "ct": f"Y3Q-{marker}"},
        "keys": {
            recipient: {"epk": "ZXBr", "iv": "aXY=", "ct": f"d3JhcHBlZC0{marker}"}
            for recipient in recipient_ids
        },
    }


async def _register(client: AsyncClient, username: str) -> dict[str, Any]:
    response = await client.post(
        f"{API}/auth/register", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 201, response.text
    payload: dict[str, Any] = response.json()
    payload["headers"] = {"Authorization": f"Bearer {payload['tokens']['access_token']}"}
    return payload


async def _direct_conversation(
    client: AsyncClient, alice: dict[str, Any], bob: dict[str, Any]
) -> str:
    response = await client.post(
        f"{API}/conversations",
        json={"type": "direct", "member_ids": [bob["user"]["id"]]},
        headers=alice["headers"],
    )
    assert response.status_code == 201, response.text
    conversation_id: str = response.json()["id"]
    return conversation_id


async def _group_conversation(
    client: AsyncClient, owner: dict[str, Any], member: dict[str, Any], title: str
) -> str:
    response = await client.post(
        f"{API}/conversations",
        json={"type": "group", "member_ids": [member["user"]["id"]], "title": title},
        headers=owner["headers"],
    )
    assert response.status_code == 201, response.text
    conversation_id: str = response.json()["id"]
    return conversation_id


async def _send(
    client: AsyncClient,
    user: dict[str, Any],
    conversation_id: str,
    recipients: list[str],
    *,
    marker: str = "cipher",
) -> dict[str, Any]:
    response = await client.post(
        f"{API}/conversations/{conversation_id}/messages",
        json={
            "client_msg_id": f"sync-{marker}",
            "kind": "text",
            "content": _envelope(recipients, marker=marker),
        },
        headers=user["headers"],
    )
    assert response.status_code == 201, response.text
    payload: dict[str, Any] = response.json()
    return payload


async def _state(client: AsyncClient, user: dict[str, Any]) -> dict[str, Any]:
    response = await client.get(f"{API}/sync/state", headers=user["headers"])
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


async def _after(
    client: AsyncClient,
    user: dict[str, Any],
    cursor: str,
    *,
    limit: int | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"cursor": cursor}
    if limit is not None:
        params["limit"] = limit
    response = await client.get(f"{API}/sync/after", params=params, headers=user["headers"])
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


@pytest.mark.integration
async def test_sync_requires_auth(client: AsyncClient) -> None:
    state = await client.get(f"{API}/sync/state")
    after = await client.get(f"{API}/sync/after", params={"cursor": "x"})
    assert state.status_code == 401
    assert after.status_code == 401


@pytest.mark.integration
async def test_state_returns_conversation_cursors_and_read_state(client: AsyncClient) -> None:
    alice = await _register(client, "alice")
    bob = await _register(client, "bob")
    conversation_id = await _direct_conversation(client, alice, bob)
    for index in range(2):
        await _send(
            client,
            alice,
            conversation_id,
            [alice["user"]["id"], bob["user"]["id"]],
            marker=f"state{index}",
        )

    state = await _state(client, bob)
    assert state["server_time"]
    assert state["cursor"]
    assert state["total"] == 1
    conversation = state["conversations"][0]
    assert conversation["id"] == conversation_id
    assert conversation["last_seq"] == 2
    assert conversation["last_read_seq"] == 0
    assert conversation["unread"] == 2
    assert conversation["last_message"]["seq"] == 2

    # 已读游标推进后，state 的 last_read_seq / unread 立即对齐（M1-SYNC-4）
    read = await client.post(
        f"{API}/conversations/{conversation_id}/read",
        json={"seq": 2},
        headers=bob["headers"],
    )
    assert read.status_code == 200, read.text
    state_after_read = await _state(client, bob)
    conversation = state_after_read["conversations"][0]
    assert conversation["last_read_seq"] == 2
    assert conversation["unread"] == 0


@pytest.mark.integration
async def test_after_pulls_missing_messages_and_same_cursor_is_idempotent(
    client: AsyncClient,
) -> None:
    alice = await _register(client, "alice")
    bob = await _register(client, "bob")
    conversation_id = await _direct_conversation(client, alice, bob)
    recipients = [alice["user"]["id"], bob["user"]["id"]]

    baseline = await _state(client, alice)
    assert baseline["total"] == 1
    assert baseline["conversations"][0]["last_seq"] == 0

    # 模拟断线期间 bob 发了两条消息
    for index in range(2):
        await _send(client, bob, conversation_id, recipients, marker=f"offline{index}")

    pulled = await _after(client, alice, baseline["cursor"])
    assert pulled["full_resync_required"] is False
    assert pulled["has_more"] is False
    assert {conversation["id"] for conversation in pulled["conversations"]} == {conversation_id}
    batches = pulled["messages"]
    assert len(batches) == 1
    assert [item["seq"] for item in batches[0]["items"]] == [1, 2]
    assert batches[0]["has_more"] is False
    assert batches[0]["latest_seq"] == 2

    # 用返回的新游标再拉：没有新数据（不重复下发）
    empty = await _after(client, alice, pulled["cursor"])
    assert empty["has_more"] is False
    assert empty["messages"] == []

    # 重复回传旧游标：返回同样内容（客户端按 seq 去重即可；服务端无状态）
    replay = await _after(client, alice, baseline["cursor"])
    replay_batches = replay["messages"]
    assert [item["seq"] for item in replay_batches[0]["items"]] == [1, 2]


@pytest.mark.integration
async def test_after_pagination_no_loss_no_duplication(client: AsyncClient) -> None:
    alice = await _register(client, "alice")
    bob = await _register(client, "bob")
    conversation_id = await _direct_conversation(client, alice, bob)
    recipients = [alice["user"]["id"], bob["user"]["id"]]
    baseline = await _state(client, alice)

    for index in range(5):
        await _send(client, bob, conversation_id, recipients, marker=f"page{index}")

    seen: list[int] = []
    cursor = baseline["cursor"]
    rounds = 0
    while True:
        rounds += 1
        assert rounds <= 10, "分页循环未收敛"
        page = await _after(client, alice, cursor, limit=2)
        for batch in page["messages"]:
            seen.extend(item["seq"] for item in batch["items"])
        cursor = page["cursor"]
        if not page["has_more"]:
            break

    assert seen == [1, 2, 3, 4, 5], "补拉必须不丢不重且按 seq 升序"
    assert rounds == 3  # limit=2：2 + 2 + 1


@pytest.mark.integration
async def test_after_reports_new_conversation_and_message(client: AsyncClient) -> None:
    alice = await _register(client, "alice")
    bob = await _register(client, "bob")
    baseline = await _state(client, alice)
    assert baseline["conversations"] == []

    group_id = await _group_conversation(client, bob, alice, title="sync-group")
    recipients = [alice["user"]["id"], bob["user"]["id"]]
    await _send(client, bob, group_id, recipients, marker="newgroup")

    pulled = await _after(client, alice, baseline["cursor"])
    conversation_ids = {conversation["id"] for conversation in pulled["conversations"]}
    assert group_id in conversation_ids
    group = next(item for item in pulled["conversations"] if item["id"] == group_id)
    assert group["last_seq"] == 1
    assert group["unread"] == 1
    batch = next(item for item in pulled["messages"] if item["conversation_id"] == group_id)
    assert [item["seq"] for item in batch["items"]] == [1]

    # 新游标之后没有更多数据
    empty = await _after(client, alice, pulled["cursor"])
    assert empty["messages"] == []
    assert empty["has_more"] is False


@pytest.mark.integration
async def test_expired_cursor_requires_full_resync(app: Any, client: AsyncClient) -> None:
    alice = await _register(client, "alice")
    bob = await _register(client, "bob")
    await _direct_conversation(client, alice, bob)

    ttl = app.state.settings.sync_cursor_ttl_seconds
    expired = encode_cursor(
        issued_at=datetime.now(UTC) - timedelta(seconds=ttl + 60),
        cursors={},
    )
    response = await client.get(
        f"{API}/sync/after", params={"cursor": expired}, headers=alice["headers"]
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["full_resync_required"] is True
    assert payload["has_more"] is False
    assert payload["messages"] == []

    # 返回的新游标可以直接用于后续增量
    fresh = await _after(client, alice, payload["cursor"])
    assert fresh["full_resync_required"] is False


@pytest.mark.integration
async def test_invalid_cursor_is_rejected(client: AsyncClient) -> None:
    alice = await _register(client, "alice")
    response = await client.get(
        f"{API}/sync/after", params={"cursor": "not-a-valid-cursor"}, headers=alice["headers"]
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
async def test_sync_is_isolated_between_users(client: AsyncClient) -> None:
    alice = await _register(client, "alice")
    bob = await _register(client, "bob")
    carol = await _register(client, "carol")
    conversation_id = await _direct_conversation(client, alice, bob)
    recipients = [alice["user"]["id"], bob["user"]["id"]]
    await _send(client, alice, conversation_id, recipients, marker="private")

    carol_state = await _state(client, carol)
    assert carol_state["total"] == 0
    pulled = await _after(client, carol, carol_state["cursor"])
    assert pulled["conversations"] == []
    assert pulled["messages"] == []

    # 伪造游标也不能越权读到别人的会话
    forged = encode_cursor(issued_at=datetime.now(UTC), cursors={conversation_id: 0})
    forged_result = await _after(client, carol, forged)
    assert forged_result["messages"] == []
    assert forged_result["conversations"] == []
