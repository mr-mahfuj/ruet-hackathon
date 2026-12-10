"""Rule Language §1.7: the Night 0 texts must compile to the documented rules.
The live test needs PUKU_API_KEY and is skipped without it."""

import os

import pytest

from src.modules.rules.rules_compiler import CompilationFailed, check_compiled, compile_ruleset

R_ATO_02 = (
    "Decline it as an account takeover and freeze the account when three things come together: "
    "the customer's latest SIM swap was 60 minutes ago or less, it's a transfer to a payee this "
    "customer has never paid before, and either the amount is at least 50000 Taka or this account "
    "already made at least 1 outgoing payment (a transfer, MFS cash-out, card payment or bill "
    "payment) in the 10 minutes before this one. Once that matches, don't check any further rules."
)
R_ATO_03 = (
    "If the customer has failed to log in 2 or more times in the 45 minutes before this event, and "
    "their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, "
    "and keep checking the rest."
)


def test_check_compiled_rejects_bad_outcomes_and_conditions():
    good = {"when": {"all": []}, "then": {"decision": "HOLD", "reason": "NONE"}, "stop": False}
    assert check_compiled(good)["then"]["freeze"] is False
    with pytest.raises(CompilationFailed):
        check_compiled(dict(good, then={"decision": "BLOCK", "reason": "NONE"}))
    with pytest.raises(CompilationFailed):
        check_compiled(dict(good, when={"fact": "x", "op": "between", "value": 1}))
    with pytest.raises(CompilationFailed):
        check_compiled({"when": {"all": []}, "then": good["then"]})


def test_disabled_rules_are_not_compiled():
    ruleset = {
        "version": "R",
        "default": {"decision": "APPROVE", "reason": "NONE"},
        "rules": [{"id": "R-1", "priority": 1, "enabled": False, "text": "anything"}],
    }
    compiled = compile_ruleset(ruleset)
    assert compiled["rules"] == [{"id": "R-1", "priority": 1, "enabled": False}]


@pytest.mark.skipif(not os.environ.get("PUKU_API_KEY"), reason="needs PUKU_API_KEY")
def test_night0_rules_compile_to_documented_json():
    ruleset = {
        "version": "R-2",
        "default": {"decision": "APPROVE", "reason": "NONE"},
        "rules": [
            {"id": "R-ATO-02", "priority": 10, "enabled": True, "text": R_ATO_02},
            {"id": "R-ATO-03", "priority": 20, "enabled": True, "text": R_ATO_03},
        ],
    }
    compiled = compile_ruleset(ruleset)
    first, second = compiled["rules"]
    assert first["when"] == {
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
    }
    assert first["then"] == {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True}
    assert first["stop"] is True
    assert second["when"] == {
        "all": [
            {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
            {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
        ]
    }
    assert second["then"] == {"decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False}
    assert second["stop"] is False


def test_spoken_negation_cannot_be_replaced_with_eq_false(monkeypatch):
    import json
    import time
    from src.modules.rules import rules_compiler as compiler

    leaf = {"fact": "txn.geo_is_home", "op": "eq", "value": False}
    body = {"when": leaf, "then": {"decision": "HOLD", "reason": "NONE"}, "stop": True}
    monkeypatch.setattr(compiler, "_call_gateway", lambda *_: json.dumps(body))
    text = "If it is not the case that the event happened in the customer's usual city or district"
    with pytest.raises(CompilationFailed, match="negation"):
        compiler._attempt(text, time.monotonic() + 5)
    body["when"] = {"not": dict(leaf, value=True)}
    assert compiler._attempt(text, time.monotonic() + 5)["when"] == body["when"]
