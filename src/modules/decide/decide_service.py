"""Process one event in its turn (SPEC §§10.1-10.5). Called with the night's lock held.

process() returns (status, body). It never raises for a valid event.

"""

import asyncio
import json
import logging
import time

from starlette.concurrency import run_in_threadpool

from ..rules.rules_features import DHAKA, IN_TYPES, OUT_TYPES, parse_ts
from ..rules.rules_service import CompilationFailed, compile_ruleset, evaluate, no_rules
from . import decide_serializer as out

log = logging.getLogger("night_watch.decide")

# SPEC §5.1 allows eight seconds including sequencing and HTTP overhead.
COMPILE_RESPONSE_BUDGET_S = 7.5


async def _install_rules(night, ruleset, arrived_at):
    remaining = arrived_at + COMPILE_RESPONSE_BUDGET_S - time.monotonic()
    try:
        compiled = await asyncio.wait_for(
            run_in_threadpool(compile_ruleset, ruleset, remaining), timeout=remaining
        )
    except (CompilationFailed, asyncio.TimeoutError):
        log.warning("ruleset %s did not compile", ruleset.get("version"))
        return 422, out.error("COMPILATION_FAILED")
    night.ruleset = compiled
    return 200, out.ack()


async def _session_start(night, event, arrived_at):
    config = event["config"]
    night.config = config
    night.gap_timeout_s = config["gap_timeout_ms"] / 1000
    night.hold_capacity = config["hold_capacity_per_hour"]
    night.accounts = {
        a["account_id"]: {"customer_id": a["customer_id"], "available": a["balance"], "frozen": False}
        for a in config["accounts"]
    }
    night.ruleset = no_rules(config["rules"])
    return await _install_rules(night, config["rules"], arrived_at)


def _analyst_verdict(night, event):
    ref = event["ref_seq"]
    hold = night.open_holds.pop(ref, None)
    if hold is not None:
        if event["verdict"] == "FRAUD":
            night.accounts[hold["account_id"]]["available"] += hold["amount"]  # released
        elif hold["internal_to"] is not None:
            night.accounts[hold["internal_to"]]["available"] += hold["amount"]  # captured
    target = night.events_by_seq.get(ref)
    if event["verdict"] == "FRAUD" and target is not None and target["type"] == "TRANSFER":
        night.confirmed_fraud_payees.add(target["counterparty"]["account_id"])
    return 200, out.ack()


def _explanation(decision, reason_codes, matched, facts):
    if matched:
        why = f"{decision} by {', '.join(matched)} ({', '.join(reason_codes)})"
    else:
        why = f"{decision} ({', '.join(reason_codes)}): no rule matched, ruleset default"
    if facts:
        why += "; facts: " + ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in facts.items())
    return why + "."


def _internal_payee(night, event):
    if event["type"] == "TRANSFER" and event["rail"] == "INTERNAL":
        return event["counterparty"]["account_id"]
    return None


def _money(night, event):
    account_id = event["account_id"]
    account = night.accounts[account_id]
    amount = event["amount"]

    # Step 1: money coming in is always credited, even into a frozen account.
    if event["type"] in IN_TYPES:
        account["available"] += amount
        return 200, out.money(
            "APPROVE", ["NONE"], [], [], account["available"], None, "APPROVE: money coming in is credited."
        )
    # Step 2: frozen account.
    if account["frozen"]:
        return 200, out.money(
            "DECLINE", ["ACCOUNT_FROZEN"], [], [], account["available"], None,
            "DECLINE: the source account is frozen.",
        )
    # Step 3: funds.
    if account["available"] < amount:
        return 200, out.money(
            "DECLINE", ["INSUFFICIENT_FUNDS"], [], [], account["available"], None,
            "DECLINE: the available balance is lower than the amount.",
        )
    # Step 4: rule engine.
    ctx = {"available_balance": account["available"], "confirmed_fraud_payees": night.confirmed_fraud_payees}
    result = evaluate(night.ruleset, event, night.history, ctx)
    decision = result["decision"]
    reason_codes = result["reason_codes"]
    explanation = _explanation(decision, reason_codes, result["matched_rules"], result["facts"])

    # Step 5: hold capacity, per Dhaka clock hour in which the held event happened.
    if decision == "HOLD":
        hour = parse_ts(event["ts"]).astimezone(DHAKA).strftime("%Y-%m-%dT%H")
        used = night.holds_per_hour.get(hour, 0)
        if used >= night.hold_capacity:
            decision = "APPROVE"
            reason_codes = ["HOLD_CAPACITY_EXCEEDED"]
            explanation += " The analysts' hold capacity for this hour is used up, so it is approved."
        else:
            night.holds_per_hour[hour] = used + 1

    # Step 6: freeze.
    actions = []
    if decision == "DECLINE" and result["freeze"]:
        actions = [out.freeze_action(account_id)]
        account["frozen"] = True

    # Step 7: apply the money effect.
    internal_to = _internal_payee(night, event)
    if decision == "APPROVE":
        account["available"] -= amount
        if internal_to is not None:
            night.accounts[internal_to]["available"] += amount
    elif decision == "HOLD":
        account["available"] -= amount
        night.open_holds[event["seq"]] = {
            "account_id": account_id,
            "amount": amount,
            "internal_to": internal_to,
        }
    return 200, out.money(
        decision, reason_codes, result["matched_rules"], actions, account["available"],
        result["facts"], explanation,
    )


async def process(night, event, arrived_at):
    event_type = event["type"]
    if event_type == "SESSION_START":
        response = await _session_start(night, event, arrived_at)
    elif event_type == "RULES_UPDATE":
        response = await _install_rules(night, event["rules"], arrived_at)
    elif event_type == "ANALYST_VERDICT":
        response = _analyst_verdict(night, event)
    elif event_type in OUT_TYPES or event_type in IN_TYPES:
        response = _money(night, event)
    else:
        response = (200, out.ack())
    night.history.append(event)
    night.events_by_seq[event["seq"]] = event
    return response
