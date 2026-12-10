"""Rule Language §§1.3-1.4: condition evaluation."""

from src.modules.rules.rules_evaluate import MISSING, evaluate_condition, facts_read

FACTS = {
    "n": 50000,
    "flag": True,
    "text": "Invest BONUS now",
    "empty": "",
    "nul": None,
}


def lookup(name):
    return FACTS.get(name, MISSING)


def leaf(fact, op, value=None):
    return {"fact": fact, "op": op, "value": value}


def check(cond):
    return evaluate_condition(cond, lookup)


def test_numeric_boundaries():
    assert check(leaf("n", "gte", 50000))
    assert not check(leaf("n", "gt", 50000))
    assert check(leaf("n", "lte", 50000))
    assert not check(leaf("n", "lt", 50000))
    assert check(leaf("n", "gt", 49999))


def test_booleans_are_not_numbers():
    assert not check(leaf("flag", "eq", 1))
    assert not check(leaf("flag", "gte", 1))
    assert check(leaf("flag", "eq", True))
    assert not check(leaf("n", "in", [True, "50000"]))
    assert check(leaf("n", "in", [1, 50000]))


def test_missing_null_and_type_mismatch_are_false_even_for_neq_and_not_in():
    for name in ("absent", "nul"):
        assert not check(leaf(name, "neq", 5))
        assert not check(leaf(name, "not_in", [1]))
        assert check(leaf(name, "is_missing"))
        assert check({"not": leaf(name, "eq", 5)})
    assert not check(leaf("text", "gt", 5))
    assert not check(leaf("n", "neq", "50000"))
    assert not check(leaf("empty", "is_missing"))


def test_in_and_not_in_with_empty_lists():
    assert not check(leaf("n", "in", []))
    assert check(leaf("n", "not_in", []))


def test_contains_any():
    assert check(leaf("text", "contains_any", ["bonus"]))
    assert not check(leaf("text", "contains_any", []))
    assert check(leaf("text", "contains_any", [""]))
    assert not check(leaf("n", "contains_any", ["5"]))
    assert check(leaf("empty", "contains_any", [""]))


def test_groups():
    assert check({"all": []})
    assert not check({"any": []})
    assert check({"any": [leaf("n", "lt", 1), leaf("flag", "eq", True)]})
    assert not check({"all": [leaf("n", "lt", 1), leaf("flag", "eq", True)]})


def test_facts_read_lists_each_name_once():
    cond = {"all": [leaf("a", "eq", 1), {"not": {"any": [leaf("b", "eq", 1), leaf("a", "gt", 0)]}}]}
    assert facts_read(cond) == ["a", "b"]
