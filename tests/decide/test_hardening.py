"""Local HTTP replays with independently specified compiled rules."""
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.decide import helpers
from tests.decide.test_decide_unit import plain, start, transfer

HERE = Path(__file__).parent
ACK = {"decision": "ACK", "reason_codes": ["NONE"], "actions": [], "matched_rules": []}
OPENING = 9007199254741065


def cases(area):
    return json.loads((HERE / f"cases.{area}.json").read_text())


def at(event, seconds):
    timestamp = datetime.fromisoformat("2026-12-10T23:00:00+06:00") + timedelta(seconds=seconds)
    return dict(event, ts=timestamp.isoformat(), received_at=timestamp.isoformat())


async def money(event, balance, facts, decision="APPROVE", reasons=("NONE",), matched=()):
    status, body = await helpers.post(event)
    assert status == 200
    explanation = body.pop("explanation")
    assert isinstance(explanation, str) and explanation.strip()
    expected = dict(decision=decision, reason_codes=list(reasons), matched_rules=list(matched),
                    actions=[], balance_after=balance, facts=facts)
    # JSON serialization distinguishes false from 0, unlike Python dict equality.
    assert json.dumps(body, sort_keys=True) == json.dumps(expected, sort_keys=True)


@pytest.mark.parametrize("case", cases("facts"), ids=lambda case: case["id"])
def test_fact_after_update(case, monkeypatch):
    helpers.use_stub_compiler(monkeypatch)
    rule_id = "Observe"
    monkeypatch.setitem(helpers.COMPILED_BY_ID, rule_id, {
        "when": {"fact": case["fact"], "op": "is_missing"},
        "then": {"decision": "APPROVE", "reason": "NONE"}, "stop": False,
    })

    async def replay():
        opening = start(balance=OPENING)
        opening["config"]["night_end"] = "2026-12-11T04:00:00+06:00"
        opening = at(opening, -1)
        opening["config"]["night_start"] = opening["ts"]
        assert await helpers.post(opening) == (200, ACK)
        await money(at(dict(transfer(2, 71), memo="কথা"), 0), OPENING - 71, {})
        ruleset = start(rules=[rule_id])["config"]["rules"]
        assert await helpers.post(at(plain(3, "RULES_UPDATE", rules=ruleset), 1)) == (200, ACK)
        expected = case["expected"]
        await money(at(transfer(4, 11), case["delay_seconds"]), OPENING - 82,
                    {case["fact"]: expected}, matched=[rule_id] if expected is None else [])

    asyncio.run(replay())
