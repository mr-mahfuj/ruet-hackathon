"""Condition evaluation for compiled rules (Rule Language §§1.3-1.4).

Every condition is exactly true or false. For every operator except
is_missing, a missing fact, a null fact, or a type the operator does not
accept makes the leaf false (this includes neq and not_in).
"""

import unicodedata

MISSING = object()  # sentinel: fact absent or not defined by the keyword table


def _is_int(value) -> bool:
    # Booleans are not numbers (Rule Language §1.4 "Types are strict").
    return type(value) is int


def _same_type(a, b) -> bool:
    if type(a) is bool or type(b) is bool:
        return type(a) is bool and type(b) is bool
    if _is_int(a) or _is_int(b):
        return _is_int(a) and _is_int(b)
    return type(a) is type(b)


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


def _leaf(value, op: str, target) -> bool:
    if op == "is_missing":
        return value is MISSING or value is None
    if value is MISSING or value is None:
        return False

    if op in ("eq", "neq"):
        if not _same_type(value, target):
            return False
        return (value == target) if op == "eq" else (value != target)

    if op in ("gt", "gte", "lt", "lte"):
        if not (_is_int(value) and _is_int(target)):
            return False
        if op == "gt":
            return value > target
        if op == "gte":
            return value >= target
        if op == "lt":
            return value < target
        return value <= target

    if op in ("in", "not_in"):
        if not isinstance(target, list):
            return False
        if isinstance(value, (list, dict)):
            return False
        found = any(_same_type(value, item) and value == item for item in target)
        return found if op == "in" else not found

    if op == "contains_any":
        if not isinstance(value, str) or not isinstance(target, list):
            return False
        haystack = _norm(value)
        return any(isinstance(item, str) and _norm(item) in haystack for item in target)

    return False  # unknown operator never matches


def evaluate_condition(condition: dict, lookup) -> bool:
    """Evaluate a condition tree. `lookup(fact_name)` returns the value or MISSING."""
    if "all" in condition:
        return all(evaluate_condition(child, lookup) for child in condition["all"])
    if "any" in condition:
        return any(evaluate_condition(child, lookup) for child in condition["any"])
    if "not" in condition:
        return not evaluate_condition(condition["not"], lookup)
    return _leaf(lookup(condition.get("fact")), condition.get("op"), condition.get("value"))


def facts_read(condition: dict) -> list:
    """Every fact name a condition reads, in first-seen order."""
    names: list = []

    def walk(node):
        if "all" in node:
            for child in node["all"]:
                walk(child)
        elif "any" in node:
            for child in node["any"]:
                walk(child)
        elif "not" in node:
            walk(node["not"])
        else:
            name = node.get("fact")
            if isinstance(name, str) and name not in names:
                names.append(name)

    walk(condition)
    return names
