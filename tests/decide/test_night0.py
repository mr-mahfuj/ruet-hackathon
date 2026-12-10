"""Replay Night 0 (P-03) in the grader's delivery order and compare every response."""

import asyncio
import json
from pathlib import Path

from tests.decide.helpers import post, use_stub_compiler

NIGHT0 = json.loads((Path(__file__).parent / "night0.json").read_text(encoding="utf-8"))


def _groups(deliveries):
    """Consecutive deliveries of one out-of-order block are sent together."""
    groups = []
    for delivery in deliveries:
        block = delivery.get("block") if delivery.get("wave") == "ooo" else None
        if groups and block is not None and groups[-1][0].get("block") == block:
            groups[-1].append(delivery)
        else:
            groups.append([delivery])
    return groups


async def _send_group(group):
    tasks = []
    for delivery in group:
        tasks.append(asyncio.create_task(post(delivery["event"])))
        await asyncio.sleep(0.02)  # the grader staggers an ooo wave by at most 100 ms
    return await asyncio.gather(*tasks)


async def _replay():
    for group in _groups(NIGHT0["deliveries"]):
        for delivery, (status, body) in zip(group, await _send_group(group)):
            seq = delivery["event"]["seq"]
            assert status == delivery["status"], (seq, body)
            for field, expected in delivery["body"].items():
                if field == "explanation":
                    assert isinstance(body.get("explanation"), str) and body["explanation"]
                else:
                    assert body.get(field) == expected, (seq, field, body.get(field), expected)


def test_night0_replay(monkeypatch):
    use_stub_compiler(monkeypatch)
    asyncio.run(asyncio.wait_for(_replay(), timeout=20))
