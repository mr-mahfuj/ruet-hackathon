"""Process one event in its turn (SPEC §§10.1-10.5). Called with the night's lock held.

process() returns (status, body). It never raises for a valid event.

Rulesets compile in the background (DECISIONS.md D-05). The expected answer to
SESSION_START and RULES_UPDATE is always the plain ACK (Rule Language §1.8), so it
is sent at once; the first money event that needs the new rules waits for them.
"""

import asyncio
import logging
import time

from starlette.concurrency import run_in_threadpool

from ..rules.rules_features import DHAKA, IN_TYPES, OUT_TYPES, parse_ts
from ..rules.rules_service import compile_ruleset, evaluate, no_rules
from . import decide_serializer as out

log = logging.getLogger("night_watch.decide")

BACKGROUND_COMPILE_S = 20.0
# SPEC §5.1: each /decide call is answered within 8 s, counted from its arrival.
RULES_WAIT_S = 6.8


def _start_compile(night, ruleset, fallback):
    """Compile `ruleset` in the background. On failure the previous ruleset stays in force
    (`fallback`, a task or a compiled ruleset), as Rule Language §1.8 says."""

    async def run():
        try:
            compiled = await run_in_threadpool(compile_ruleset, ruleset, BACKGROUND_COMPILE_S)
        except Exception:  # noqa: BLE001 - CompilationFailed or a gateway problem
            log.warning("ruleset %s did not compile", ruleset.get("version"))
            compiled = await fallback if isinstance(fallback, asyncio.Task) else fallback
        if night.ruleset_task is task:
            night.last_ready = compiled
        return compiled

    task = asyncio.create_task(run())
    night.ruleset_task = task


async def _live_rules(night, arrived_at):
    """The ruleset in force for this event, waiting for a compile still in progress."""
    task = night.ruleset_task
    if task.done():
        return task.result()
    remaining = arrived_at + RULES_WAIT_S - time.monotonic()
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=max(0.05, remaining))
    except asyncio.TimeoutError:
        log.warning("session %s: rules not ready in time, using the last ready ruleset", night.session_id)
        return night.last_ready


async def _session_start(night, event):
    config = event["config"]
    night.config = config
    night.gap_timeout_s = config["gap_timeout_ms"] / 1000
    night.hold_capacity = config["hold_capacity_per_hour"]
    night.accounts = {
        a["account_id"]: {"customer_id": a["customer_id"], "available": a["balance"], "frozen": False}
        for a in config["accounts"]
    }
    # Until the rules compile (or if they never do), events get the ruleset's default.
    night.last_ready = no_rules(config["rules"])
    _start_compile(night, config["rules"], night.last_ready)
    return 200, out.ack()


async def _rules_update(night, event):
    _start_compile(night, event["rules"], night.ruleset_task)
    return 200, out.ack()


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
        why += "; facts: " + ", ".join(f"{k}={v}" for k, v in facts.items())
    return why + "."


def _internal_payee(night, event):
    if event["type"] == "TRANSFER" and event["rail"] == "INTERNAL":
        return event["counterparty"]["account_id"]
    return None


async def _money(night, event, arrived_at):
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
    result = evaluate(await _live_rules(night, arrived_at), event, night.history, ctx)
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
        response = await _session_start(night, event)
    elif event_type == "RULES_UPDATE":
        response = await _rules_update(night, event)
    elif event_type == "ANALYST_VERDICT":
        response = _analyst_verdict(night, event)
    elif event_type in OUT_TYPES or event_type in IN_TYPES:
        response = await _money(night, event, arrived_at)
    else:
        response = (200, out.ack())
    night.history.append(event)
    night.events_by_seq[event["seq"]] = event
    return response
