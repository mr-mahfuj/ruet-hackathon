"""The only place /decide response bodies are built (SPEC §§8.1, 8.2, 8.4)."""


def ack() -> dict:
    # SPEC §8.2: the correct response for every non-money event.
    return {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


def money(decision, reason_codes, matched_rules, actions, balance_after, facts, explanation) -> dict:
    body = {
        "decision": decision,
        "reason_codes": list(reason_codes),
        "matched_rules": list(matched_rules),
        "actions": list(actions),
        "balance_after": balance_after,
    }
    # SPEC §8.2: responses that did not reach the rule engine may omit facts or send {}.
    body["facts"] = facts if facts is not None else {}
    body["explanation"] = explanation
    return body


def freeze_action(account_id: str) -> dict:
    return {"type": "FREEZE", "account_id": account_id}


def error(code: str) -> dict:
    return {"error": code}
