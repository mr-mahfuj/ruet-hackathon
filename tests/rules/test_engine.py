"""Engine and features against the documented Night 0 (P-03) flow and the R-2 rules
compiled in Rule Language §1.7."""

from src.modules.rules.rules_engine import run_ruleset
from src.modules.rules.rules_evaluate import MISSING
from src.modules.rules.rules_features import compute_feature, make_lookup

CUSTOMER = {
    "id": "C-113",
    "segment": "SALARIED",
    "age_band": "26-35",
    "avg_monthly_out": 30000,
    "home_geo": "Rajshahi",
    "account_age_days": 1460,
    "last_active_days": 1,
}


def ev(seq, ts, type_, **fields):
    return {"session_id": "S", "seq": seq, "type": type_, "ts": f"2026-12-10T{ts}+06:00", **fields}


HISTORY = [
    ev(2, "22:40:00", "LOGIN", customer=CUSTOMER, device_id="D-ff02", geo="Dhaka", success=False),
    ev(3, "23:03:00", "LOGIN", customer=CUSTOMER, device_id="D-ff02", geo="Dhaka", success=False),
    ev(4, "23:05:00", "SIM_SWAP", customer=CUSTOMER),
    ev(5, "23:10:00", "RULES_UPDATE", rules={}),
]

TRANSFER = ev(
    6,
    "23:20:00",
    "TRANSFER",
    customer=CUSTOMER,
    account_id="A-113",
    amount=15000,
    rail="NPSB",
    device_id="D-ff02",
    geo="Dhaka",
    counterparty={"account_id": "X-771", "bank": "Eastern Bank", "name": "Rakib Traders", "first_seen": None},
    memo="invest bonus",
)

R2 = {
    "default": {"decision": "APPROVE", "reason": "NONE"},
    "rules": [
        {
            "id": "R-ATO-02",
            "priority": 10,
            "enabled": True,
            "when": {
                "all": [
                    {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
                    {"fact": "counterparty.is_new", "op": "eq", "value": True},
                    {
                        "any": [
                            {"fact": "event.amount", "op": "gte", "value": 50000},
                            {"fact": "f.out_count_10m", "op": "gte", "value": 1},
                        ]
                    },
                ]
            },
            "then": {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True},
            "stop": True,
        },
        {
            "id": "R-ATO-03",
            "priority": 20,
            "enabled": True,
            "when": {
                "all": [
                    {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
                    {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
                ]
            },
            "then": {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False},
            "stop": False,
        },
    ],
}

CTX = {"available_balance": 80000, "confirmed_fraud_payees": set()}


def test_night0_seq6_hold_by_r_ato_03():
    result = run_ruleset(R2, TRANSFER, HISTORY, CTX)
    assert result["decision"] == "HOLD"
    assert result["reason_codes"] == ["ACCOUNT_TAKEOVER"]
    assert result["matched_rules"] == ["R-ATO-03"]
    assert result["freeze"] is False
    assert result["facts"] == {
        "f.mins_since_sim_swap": 15,
        "counterparty.is_new": True,
        "f.out_count_10m": 0,
        "f.failed_logins_45m": 2,
    }


def test_stop_rule_that_matches_ends_evaluation_and_freezes():
    big = dict(TRANSFER, amount=50000)
    result = run_ruleset(R2, big, HISTORY, CTX)
    assert result["decision"] == "DECLINE"
    assert result["matched_rules"] == ["R-ATO-02"]
    assert result["freeze"] is True


def test_no_match_gives_default_and_disabled_rules_are_skipped():
    rules = {"default": R2["default"], "rules": [dict(r, enabled=False) for r in R2["rules"]]}
    result = run_ruleset(rules, TRANSFER, HISTORY, CTX)
    assert result["decision"] == "APPROVE"
    assert result["reason_codes"] == ["NONE"]
    assert result["matched_rules"] == []
    assert result["facts"] == {}


def test_most_severe_decision_wins_when_several_rules_match():
    hold = R2["rules"][1]
    decline = dict(hold, id="R-Z", priority=30, then={"decision": "DECLINE", "reason": "MULE_ACTIVITY", "freeze": False})
    rules = {"default": R2["default"], "rules": [hold, decline]}
    result = run_ruleset(rules, TRANSFER, HISTORY, CTX)
    assert result["decision"] == "DECLINE"
    assert result["reason_codes"] == ["ACCOUNT_TAKEOVER", "MULE_ACTIVITY"]
    assert result["matched_rules"] == ["R-ATO-03", "R-Z"]


def test_window_includes_both_ends():
    # failed login at 22:40, transfer at 23:20: exactly 40 minutes earlier
    assert compute_feature("f.failed_logins_45m", TRANSFER, HISTORY[:1]) == 1
    late = dict(TRANSFER, ts="2026-12-10T23:25:01+06:00")
    assert compute_feature("f.failed_logins_45m", late, HISTORY[:1]) == 0


def test_feature_missing_when_current_event_has_no_key_or_nothing_counts():
    assert compute_feature("f.card_30m", TRANSFER, HISTORY) is MISSING
    assert compute_feature("f.tr_max_60m", TRANSFER, HISTORY) is MISSING
    assert compute_feature("f.mins_since_login", TRANSFER, HISTORY) is MISSING
    assert compute_feature("f.out_sum_30m_inc", TRANSFER, HISTORY) == 15000
    assert compute_feature("f.senders_15m", TRANSFER, HISTORY) == 1


def test_builtin_facts():
    lookup = make_lookup(TRANSFER, HISTORY, CTX)
    assert lookup("account.balance") == 80000
    assert lookup("txn.hour") == 23
    assert lookup("txn.geo_is_home") is False
    assert lookup("txn.amount_pct_of_monthly_avg") == 50
    assert lookup("counterparty.confirmed_fraud") is False
    assert lookup("counterparty.first_seen_days") is MISSING
    assert lookup("counterparty.mins_since_beneficiary_add") is MISSING
    assert lookup("f.failed_logins_50m") is MISSING
    assert lookup("event.memo") == "invest bonus"
    old_payee = dict(TRANSFER, counterparty=dict(TRANSFER["counterparty"], first_seen="2026-12-01"))
    assert make_lookup(old_payee, HISTORY, CTX)("counterparty.first_seen_days") == 9
