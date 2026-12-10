import asyncio
import json
from pathlib import Path

import pytest

from src.main import app
from tests.decide.offline_scenarios import replay_offline as replay_offline

TESTCASES_DIR = Path(__file__).resolve().parent.parent / "testcases"
CASE_FILES = sorted(TESTCASES_DIR.glob("*.json"))


async def _post_decide(payload: dict) -> tuple[int, dict, dict[bytes, bytes]]:
    """Send a POST /decide request directly to the ASGI app without httpx."""
    raw_body = json.dumps(payload).encode("utf-8")
    sent = False
    messages = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/decide",
        "query_string": b"",
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(raw_body)).encode("ascii")),
        ],
    }

    await app(scope, receive, send)

    response_start = next(m for m in messages if m["type"] == "http.response.start")
    body_bytes = b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body"
    )
    headers = {k.lower(): v for k, v in response_start.get("headers", [])}
    parsed_body = json.loads(body_bytes) if body_bytes else {}
    return response_start["status"], parsed_body, headers


def _group_deliveries(deliveries: list[dict]) -> list[list[dict]]:
    """Group consecutive out-of-order block deliveries for concurrent dispatch."""
    groups: list[list[dict]] = []
    idx = 0
    while idx < len(deliveries):
        current = deliveries[idx]
        if current.get("wave") == "ooo" and "block" in current:
            block_id = current["block"]
            group = [current]
            idx += 1
            while (
                idx < len(deliveries)
                and deliveries[idx].get("wave") == "ooo"
                and deliveries[idx].get("block") == block_id
            ):
                group.append(deliveries[idx])
                idx += 1
            groups.append(group)
        else:
            groups.append([current])
            idx += 1
    return groups


def _assert_delivery_response(
    delivery: dict,
    actual_status: int,
    actual_body: dict,
    headers: dict[bytes, bytes],
) -> None:
    expected_status = delivery["status"]
    expected_body = delivery["body"]

    assert actual_status == expected_status, (
        f"Expected status {expected_status}, got {actual_status}: {actual_body}"
    )
    assert headers.get(b"content-type", b"").startswith(b"application/json")

    for key, expected_val in expected_body.items():
        if key == "explanation":
            assert isinstance(actual_body.get("explanation"), str)
            assert actual_body["explanation"]
        else:
            assert actual_body.get(key) == expected_val, (
                f"Field {key!r} mismatch: expected {expected_val!r}, "
                f"got {actual_body.get(key)!r}"
            )


async def _run_scenario(case_path: Path) -> None:
    scenario = json.loads(case_path.read_text(encoding="utf-8"))
    for group in _group_deliveries(scenario["deliveries"]):
        if len(group) == 1:
            results = [await _post_decide(group[0]["event"])]
        else:
            results = await asyncio.gather(
                *(_post_decide(item["event"]) for item in group)
            )
        for delivery, (status, body, headers) in zip(group, results):
            _assert_delivery_response(delivery, status, body, headers)


@pytest.mark.parametrize("case_path", CASE_FILES, ids=lambda p: p.stem)
def test_night_watch_scenario(case_path: Path) -> None:
    """Replay Night Watch JSON scenario deliveries against POST /decide."""
    asyncio.run(asyncio.wait_for(_run_scenario(case_path), timeout=15))
