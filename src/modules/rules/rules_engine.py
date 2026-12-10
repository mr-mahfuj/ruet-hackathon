"""Run a compiled ruleset against one event (Rule Language §§1.1-1.3).

A compiled ruleset is:
  {"default": {"decision", "reason"},
   "rules": [{"id", "priority", "enabled", "when", "then": {"decision", "reason", "freeze"},
              "stop"}]}
"""

from .rules_evaluate import MISSING, evaluate_condition, facts_read
from .rules_features import is_known_keyword, make_lookup

SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}


def ordered_enabled(rules: list) -> list:
    """Enabled rules, lower priority first, ties by id in codepoint order."""
    return sorted((r for r in rules if r.get("enabled")), key=lambda r: (r["priority"], r["id"]))


def combine(matched: list, default: dict) -> dict:
    """Turn the matched rules into one outcome. See DECISIONS.md D-01."""
    if not matched:
        return {
            "decision": default["decision"],
            "reason_codes": [default.get("reason") or "NONE"],
            "freeze": False,
        }
    decision = max((r["then"]["decision"] for r in matched), key=lambda d: SEVERITY[d])
    reasons = []
    for rule in matched:
        reason = rule["then"].get("reason", "NONE")
        if reason != "NONE" and reason not in reasons:
            reasons.append(reason)
    freeze = decision == "DECLINE" and any(
        r["then"]["decision"] == "DECLINE" and r["then"].get("freeze") for r in matched
    )
    return {"decision": decision, "reason_codes": reasons or ["NONE"], "freeze": freeze}


def fact_names(rules: list) -> list:
    """Built-in facts and features read by the enabled rules (never event.* fields)."""
    names = []
    for rule in ordered_enabled(rules):
        for name in facts_read(rule["when"]):
            if name.startswith("event.") or not is_known_keyword(name):
                continue
            if name not in names:
                names.append(name)
    return names


def run_ruleset(compiled: dict, event: dict, history: list, ctx: dict) -> dict:
    """Evaluate the live ruleset for an event that reached step 4 of the pipeline."""
    lookup = make_lookup(event, history, ctx)
    matched = []
    for rule in ordered_enabled(compiled["rules"]):
        if evaluate_condition(rule["when"], lookup):
            matched.append(rule)
            if rule.get("stop"):
                break
    outcome = combine(matched, compiled["default"])
    facts = {}
    for name in fact_names(compiled["rules"]):
        value = lookup(name)
        facts[name] = None if value is MISSING else value
    return {
        "decision": outcome["decision"],
        "reason_codes": outcome["reason_codes"],
        "matched_rules": [r["id"] for r in matched],
        "freeze": outcome["freeze"],
        "facts": facts,
    }
