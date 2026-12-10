"""POST /decide behaviour: validation, idempotency, ordering, money mechanics."""

import asyncio

import pytest

from tests.decide import helpers
from tests.decide.helpers import post

CUSTOMER = {
    "id": "C-1",
    "segment": "SALARIED",
    "age_band": "26-35",
    "account_age_days": 100,
    "last_active_days": 1,
    "avg_monthly_out": 30000,
    "home_geo": "Dhaka",
}
HOLD_ALL = {"when": {"all": []}, "then": {"decision": "HOLD", "reason": "MULE_ACTIVITY", "freeze": False}, "stop": False}
DECLINE_BIG = {
    "when": {"fact": "event.amount", "op": "gte", "value": 50000},
    "then": {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True},
    "stop": True,
}


@pytest.fixture(autouse=True)
def stub(monkeypatch):
    helpers.use_stub_compiler(monkeypatch)
    monkeypatch.setitem(helpers.COMPILED_BY_ID, "T-HOLD", HOLD_ALL)
    monkeypatch.setitem(helpers.COMPILED_BY_ID, "T-BIG", DECLINE_BIG)


def ts(minute, second=0):
    return f"2026-12-10T23:{minute:02d}:{second:02d}+06:00"


def start(session="S-1", rules=(), capacity=5, balance=100000, gap_ms=300):
    return {
        "session_id": session, "seq": 1, "type": "SESSION_START", "ts": ts(0), "received_at": ts(0),
        "config": {
            "night_start": ts(0), "night_end": ts(59), "hold_capacity_per_hour": capacity,
            "gap_timeout_ms": gap_ms,
            "accounts": [
                {"account_id": "A-1", "customer_id": "C-1", "balance": balance},
                {"account_id": "A-2", "customer_id": "C-2", "balance": 0},
            ],
            "rules": {
                "version": "T", "default": {"decision": "APPROVE", "reason": "NONE"},
                "rules": [{"id": r, "priority": i, "enabled": True, "text": r} for i, r in enumerate(rules)],
            },
        },
    }


def transfer(seq, amount, session="S-1", rail="NPSB", payee="X-9", minute=None):
    minute = seq if minute is None else minute
    return {
        "session_id": session, "seq": seq, "type": "TRANSFER", "ts": ts(minute), "received_at": ts(minute),
        "customer": CUSTOMER, "account_id": "A-1", "amount": amount, "rail": rail,
        "device_id": "D-1", "geo": "Dhaka",
        "counterparty": {"account_id": payee, "bank": "B", "name": "N", "first_seen": None},
    }


def plain(seq, type_, session="S-1", **fields):
    return {"session_id": session, "seq": seq, "type": type_, "ts": ts(seq), "received_at": ts(seq), **fields}


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, timeout=15))


def test_validation_errors():
    async def scenario():
        assert await post(None, raw=b"{bad") == (400, {"error": "MALFORMED_JSON"})
        assert await post([1, 2]) == (400, {"error": "MALFORMED_JSON"})
        assert await post(plain(2, "NOPE")) == (400, {"error": "UNKNOWN_TYPE"})
        assert await post(plain(2, "SESSION_END", session="S-none")) == (400, {"error": "UNKNOWN_SESSION"})
        assert (await post(start()))[0] == 200
        bad = transfer(2, 100)
        bad["amount"] = 0
        assert await post(bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(2, 100)
        bad["amount"] = True
        assert await post(bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(2, 100, rail="SWIFT")
        assert await post(bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(2, 100)
        bad["ts"] = "2026-12-10 23:02:00"
        assert await post(bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(2, 100)
        bad["device_id"] = None
        assert await post(bad) == (400, {"error": "MISSING_FIELD"})
        bad = transfer(2, 100)
        del bad["counterparty"]["first_seen"]
        assert await post(bad) == (400, {"error": "MISSING_FIELD"})
        bad = transfer(2, 100)
        bad["account_id"] = "A-404"
        assert await post(bad) == (400, {"error": "UNKNOWN_ACCOUNT"})
        bad = transfer(2, 100, rail="INTERNAL", payee="A-404")
        assert await post(bad) == (400, {"error": "UNKNOWN_ACCOUNT"})
        # invalid events take no turn: seq 2 is still free
        status, body = await post(transfer(2, 100))
        assert status == 200 and body["decision"] == "APPROVE" and body["balance_after"] == 99900

    run(scenario())


def test_duplicate_mismatch_and_stale():
    async def scenario():
        await post(start(gap_ms=200))
        first = await post(transfer(2, 100))
        assert await post(transfer(2, 100)) == first
        assert await post(transfer(2, 999)) == (409, {"error": "PAYLOAD_MISMATCH"})
        # seq 3 is lost: seq 4 waits for the gap timeout, then the night moves on
        status, body = await post(transfer(4, 100))
        assert status == 200 and body["balance_after"] == 99800
        assert await post(transfer(3, 100)) == (409, {"error": "STALE_SEQ"})

    run(scenario())


def test_compilation_failure_still_acks_and_keeps_previous_rules():
    """D-05: the expected answer is always the ACK. A failed SESSION_START compile leaves
    only the default; a failed RULES_UPDATE keeps the previous ruleset."""

    async def scenario():
        failing = start(rules=("UNKNOWN",))
        ack = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
        assert await post(failing) == (200, ack)
        assert await post(failing) == (200, ack)
        status, body = await post(transfer(2, 100))
        assert body["decision"] == "APPROVE" and body["matched_rules"] == []

        helpers.decide_repo.reset()
        await post(start(rules=("T-HOLD",)))
        bad_update = plain(2, "RULES_UPDATE", rules={
            "version": "U", "default": {"decision": "APPROVE", "reason": "NONE"},
            "rules": [{"id": "UNKNOWN", "priority": 1, "enabled": True, "text": "x"}],
        })
        assert await post(bad_update) == (200, ack)
        status, body = await post(transfer(3, 100))
        assert body["decision"] == "HOLD" and body["matched_rules"] == ["T-HOLD"]

    run(scenario())


def test_payment_waits_for_a_slow_compile(monkeypatch):
    import time

    def slow(ruleset, budget_s=None):
        time.sleep(1.0)
        return helpers.stub_compile(ruleset)

    monkeypatch.setattr(helpers.decide_service, "compile_ruleset", slow)

    async def scenario():
        assert (await post(start(rules=("T-HOLD",))))[0] == 200
        status, body = await post(transfer(2, 100))
        assert body["decision"] == "HOLD"

    run(scenario())


def test_funds_freeze_and_frozen():
    async def scenario():
        await post(start(rules=("T-BIG",), balance=60000))
        status, body = await post(transfer(2, 70000))
        assert body["reason_codes"] == ["INSUFFICIENT_FUNDS"] and body["balance_after"] == 60000
        status, body = await post(transfer(3, 50000))
        assert body["decision"] == "DECLINE"
        assert body["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
        assert body["facts"] == {}
        status, body = await post(transfer(4, 10))
        assert body["reason_codes"] == ["ACCOUNT_FROZEN"] and body["matched_rules"] == []
        income = plain(5, "SALARY_CREDIT", customer=CUSTOMER, account_id="A-1", amount=500, source="ACME")
        status, body = await post(income)
        assert body["decision"] == "APPROVE" and body["balance_after"] == 60500

    run(scenario())


def test_hold_capacity_and_verdicts():
    async def scenario():
        await post(start(rules=("T-HOLD",), capacity=2))
        assert (await post(transfer(2, 1000)))[1]["decision"] == "HOLD"
        assert (await post(transfer(3, 1000, rail="INTERNAL", payee="A-2")))[1]["decision"] == "HOLD"
        status, body = await post(transfer(4, 1000))
        assert body["decision"] == "APPROVE"
        assert body["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"] and body["matched_rules"] == ["T-HOLD"]
        assert body["balance_after"] == 97000
        await post(plain(5, "ANALYST_VERDICT", ref_seq=2, verdict="FRAUD"))  # released
        await post(plain(6, "ANALYST_VERDICT", ref_seq=3, verdict="LEGIT"))  # captured, A-2 credited
        await post(plain(7, "ANALYST_VERDICT", ref_seq=2, verdict="LEGIT"))  # already resolved
        income = plain(8, "REMITTANCE_IN", customer=CUSTOMER, account_id="A-1", amount=1, source_country="AE")
        assert (await post(income))[1]["balance_after"] == 98001

    run(scenario())


def test_burst_never_overdraws():
    async def scenario():
        await post(start(balance=10000, gap_ms=1500))
        events = [transfer(seq, 1000, minute=2) for seq in range(2, 32)]
        events.reverse()  # worst case: every event arrives before the ones it follows
        results = await asyncio.gather(*(post(e) for e in events))
        decisions = [body["decision"] for _, body in results]
        assert decisions.count("APPROVE") == 10
        assert all(body["balance_after"] >= 0 for _, body in results)

    run(scenario())
