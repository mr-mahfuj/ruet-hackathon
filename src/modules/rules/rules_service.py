"""Public interface of the rules module, for the decide module.

    compiled = compile_ruleset(ruleset, budget_s)   # SESSION_START config.rules / RULES_UPDATE rules
                                                    # raises CompilationFailed (see DECISIONS.md D-05)
    result = evaluate(compiled, event, history, ctx)
        # step 4 of SPEC §10.2, only for events that reach the rule engine
        # history: earlier valid, non-duplicate events of the night, in seq order
        # ctx: {"available_balance": int, "confirmed_fraud_payees": set}
        # result: {"decision", "reason_codes", "matched_rules", "freeze", "facts"}

compile_ruleset blocks on network calls (up to budget_s): call it from a
worker thread (for example starlette.concurrency.run_in_threadpool).
"""

from .rules_compiler import CompilationFailed, compile_ruleset
from .rules_engine import run_ruleset


def no_rules(ruleset: dict) -> dict:
    """The ruleset in force after a failed SESSION_START: no rules, only the default."""
    default = (ruleset or {}).get("default") or {}
    return {
        "version": (ruleset or {}).get("version"),
        "default": {
            "decision": default.get("decision", "APPROVE"),
            "reason": default.get("reason", "NONE"),
        },
        "rules": [],
    }


def evaluate(compiled: dict, event: dict, history: list, ctx: dict) -> dict:
    return run_ruleset(compiled, event, history, ctx)


__all__ = ["CompilationFailed", "compile_ruleset", "evaluate", "no_rules"]
