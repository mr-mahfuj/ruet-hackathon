"""Built-in facts and features (Rule Language §§1.5-1.6 and the keyword table).

`history` is every valid, non-duplicate event already processed in the night,
in seq order. `ctx` carries the state only the decide module knows:
  - "available_balance": available balance of account_id just before this event
  - "confirmed_fraud_payees": set of payee account ids confirmed as FRAUD
"""

from datetime import date, datetime, timedelta, timezone

from .rules_evaluate import MISSING

DHAKA = timezone(timedelta(hours=6))

OUT_TYPES = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")
IN_TYPES = ("SALARY_CREDIT", "REMITTANCE_IN")

# The key a feature shares with the current event (Rule Language §1.6 item 3).
KEY_PATHS = {
    "account": "account_id",
    "customer": "customer.id",
    "card": "card_id",
    "device": "device_id",
    "payee": "counterparty.account_id",
}


def get_path(event: dict, path: str):
    """Value at a dotted path, or MISSING if absent or null."""
    node = event
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return MISSING
        node = node[part]
    return MISSING if node is None else node


def parse_ts(value) -> datetime:
    return datetime.fromisoformat(value)


def is_money_out(event: dict) -> bool:
    return event.get("type") in OUT_TYPES


# --------------------------------------------------------------------------- features


def _failed(e):
    return e.get("success") is False


def _succeeded(e):
    return e.get("success") is True


def _amount_at_least_10000(e):
    a = e.get("amount")
    return type(a) is int and a >= 10000


def _amount_at_most_100(e):
    a = e.get("amount")
    return type(a) is int and a <= 100


def _payee_never_paid(e):
    return get_path(e, "counterparty.first_seen") is MISSING


def _feature(kind, types, key, window=None, field=None, include_current=False, where=None):
    return {
        "kind": kind,  # count | distinct | sum | max | last | mins_since
        "types": types,
        "key": key,
        "window": window,  # minutes, or None for "latest earlier"
        "field": field,  # value path for distinct / sum / max / last
        "include_current": include_current,
        "where": where,  # extra filter on a candidate event
    }


FEATURES = {
    "f.agents_90m": _feature("distinct", ("MFS_CASHOUT",), "account", 90, "agent_id", True),
    "f.bills_20m": _feature("count", ("BILL_PAY",), "account", 20),
    "f.card_30m": _feature("count", ("CARD_TXN",), "card", 30),
    "f.card_cnt_5m": _feature("count", ("CARD_TXN",), "card", 5),
    "f.card_count_10m": _feature("count", ("CARD_TXN",), "card", 10),
    "f.card_max_120m": _feature("max", ("CARD_TXN",), "card", 120, "amount", True),
    "f.card_max_30m": _feature("max", ("CARD_TXN",), "card", 30, "amount"),
    "f.card_txn_15m": _feature("count", ("CARD_TXN",), "card", 15),
    "f.cash_count_60m": _feature("count", ("MFS_CASHOUT",), "customer", 60),
    "f.cash_max_45m": _feature("max", ("MFS_CASHOUT",), "account", 45, "amount"),
    "f.cashouts_10m": _feature("count", ("MFS_CASHOUT",), "account", 10),
    "f.cp_senders_30m": _feature("distinct", ("TRANSFER",), "payee", 30, "account_id", True),
    "f.cust_amt_60m": _feature("sum", ("TRANSFER", "LOGIN"), "customer", 60, "amount"),
    "f.dev_big_60m": _feature(
        "count", ("TRANSFER", "MFS_CASHOUT"), "device", 60, where=_amount_at_least_10000
    ),
    "f.dev_fail_30m": _feature("count", ("LOGIN",), "device", 30, where=_failed),
    "f.dev_people_60m": _feature("distinct", ("LOGIN", "TRANSFER"), "device", 60, "customer.id"),
    "f.devices_60m": _feature("distinct", ("LOGIN",), "customer", 60, "device_id"),
    "f.failed_25m": _feature("count", ("LOGIN",), "customer", 25, where=_failed),
    "f.last_memo": _feature("last", ("TRANSFER",), "account", field="memo"),
    "f.last_out_memo": _feature("last", ("TRANSFER", "MFS_CASHOUT"), "account", field="memo"),
    "f.last_reset_method": _feature("last", ("PASSWORD_RESET",), "customer", field="method"),
    "f.mins_since_device_change": _feature("mins_since", ("DEVICE_CHANGE",), "customer"),
    "f.mins_since_fail": _feature("mins_since", ("LOGIN",), "customer", where=_failed),
    "f.mins_since_login": _feature("mins_since", ("LOGIN",), "customer", where=_succeeded),
    "f.mins_since_out": _feature("mins_since", OUT_TYPES, "account"),
    "f.mins_since_reset": _feature("mins_since", ("PASSWORD_RESET",), "customer"),
    "f.mins_since_sim_swap": _feature("mins_since", ("SIM_SWAP",), "customer"),
    "f.new_device": _feature("last", ("DEVICE_CHANGE",), "customer", field="new_device_id"),
    "f.out_cnt_60m": _feature("count", OUT_TYPES, "account", 60),
    "f.out_new_sum_90m": _feature(
        "sum", ("TRANSFER",), "account", 90, "amount", where=_payee_never_paid
    ),
    "f.out_sum_30m_inc": _feature("sum", OUT_TYPES, "account", 30, "amount", True),
    "f.payers_60m": _feature("distinct", ("TRANSFER",), "payee", 60, "account_id"),
    "f.senders_15m": _feature("distinct", ("TRANSFER",), "payee", 15, "account_id", True),
    "f.senders_to_cp_60m": _feature("distinct", ("TRANSFER",), "payee", 60, "account_id", True),
    "f.small_card_10m": _feature("count", ("CARD_TXN",), "card", 10, where=_amount_at_most_100),
    "f.tr_max_60m": _feature("max", ("TRANSFER",), "account", 60, "amount"),
}
for _n in (20, 30, 45, 60):
    FEATURES[f"f.failed_logins_{_n}m"] = _feature("count", ("LOGIN",), "customer", _n, where=_failed)
for _n in (10, 15, 20, 25, 30):
    FEATURES[f"f.out_count_{_n}m"] = _feature("count", OUT_TYPES, "account", _n)
for _n in (15, 30, 60, 90):
    FEATURES[f"f.out_sum_{_n}m"] = _feature("sum", OUT_TYPES, "account", _n, "amount")


def _same_value(a, b) -> bool:
    # Values of different types differ; booleans are not numbers.
    return type(a) is type(b) and a == b


def _qualifies(spec, candidate, key_path, key_value) -> bool:
    if candidate.get("type") not in spec["types"]:
        return False
    if not _same_value(get_path(candidate, key_path), key_value):
        return False
    return spec["where"] is None or spec["where"](candidate)


def compute_feature(name: str, event: dict, history: list):
    spec = FEATURES.get(name)
    if spec is None:
        return MISSING
    key_path = KEY_PATHS[spec["key"]]
    key_value = get_path(event, key_path)
    if key_value is MISSING:
        return MISSING

    now = parse_ts(event["ts"])
    start = now - timedelta(minutes=spec["window"]) if spec["window"] is not None else None
    picked = []
    for past in history:
        if not _qualifies(spec, past, key_path, key_value):
            continue
        ts = parse_ts(past["ts"])
        if start is not None and not (start <= ts <= now):
            continue
        picked.append(past)
    if spec["include_current"] and _qualifies(spec, event, key_path, key_value):
        picked.append(event)

    kind = spec["kind"]
    if kind == "count":
        return len(picked)
    if kind == "distinct":
        seen = set()
        for e in picked:
            value = get_path(e, spec["field"])
            if value is not MISSING:
                seen.add((type(value).__name__, repr(value)))
        return len(seen)
    if kind == "sum":
        return sum(e[spec["field"]] for e in picked if type(e.get(spec["field"])) is int)
    if kind == "max":
        values = [e[spec["field"]] for e in picked if type(e.get(spec["field"])) is int]
        return max(values) if values else MISSING
    if not picked:
        return MISSING
    latest = picked[-1]  # history is in seq order, so the last one is the latest
    if kind == "last":
        return get_path(latest, spec["field"])
    # mins_since: whole minutes, rounded down
    return int((now - parse_ts(latest["ts"])).total_seconds() // 60)


# ------------------------------------------------------------------------ built-in facts


def _txn_hour(event, history, ctx):
    if not is_money_out(event):
        return MISSING
    return parse_ts(event["ts"]).astimezone(DHAKA).hour


def _account_balance(event, history, ctx):
    if not is_money_out(event):
        return MISSING
    value = ctx.get("available_balance")
    return MISSING if value is None else value


def _geo_is_home(event, history, ctx):
    if not is_money_out(event):
        return MISSING
    geo = get_path(event, "geo")
    if geo is MISSING:
        return MISSING
    return geo == get_path(event, "customer.home_geo")


def _amount_pct(event, history, ctx):
    if not is_money_out(event):
        return MISSING
    amount = get_path(event, "amount")
    avg = get_path(event, "customer.avg_monthly_out")
    if type(amount) is not int or type(avg) is not int:
        return MISSING
    return (amount * 100) // max(1, avg)


def _is_transfer_with_payee(event) -> bool:
    return event.get("type") == "TRANSFER" and isinstance(event.get("counterparty"), dict)


def _cp_is_new(event, history, ctx):
    if not _is_transfer_with_payee(event) or "first_seen" not in event["counterparty"]:
        return MISSING
    return event["counterparty"]["first_seen"] is None


def _cp_first_seen_days(event, history, ctx):
    if not _is_transfer_with_payee(event):
        return MISSING
    first_seen = get_path(event, "counterparty.first_seen")
    if first_seen is MISSING:
        return MISSING
    try:
        first = date.fromisoformat(first_seen)
    except (TypeError, ValueError):
        return MISSING
    return (parse_ts(event["ts"]).astimezone(DHAKA).date() - first).days


def _cp_confirmed_fraud(event, history, ctx):
    if not _is_transfer_with_payee(event):
        return MISSING
    payee = get_path(event, "counterparty.account_id")
    return payee in ctx.get("confirmed_fraud_payees", set())


def _cp_mins_since_beneficiary_add(event, history, ctx):
    if not _is_transfer_with_payee(event):
        return MISSING
    payee = get_path(event, "counterparty.account_id")
    customer = get_path(event, "customer.id")
    if payee is MISSING or customer is MISSING:
        return MISSING
    latest = None
    for past in history:
        if (
            past.get("type") == "BENEFICIARY_ADD"
            and _same_value(get_path(past, "customer.id"), customer)
            and _same_value(get_path(past, "beneficiary.account_id"), payee)
        ):
            latest = past
    if latest is None:
        return MISSING
    return int((parse_ts(event["ts"]) - parse_ts(latest["ts"])).total_seconds() // 60)


BUILTINS = {
    "account.balance": _account_balance,
    "txn.hour": _txn_hour,
    "txn.geo_is_home": _geo_is_home,
    "txn.amount_pct_of_monthly_avg": _amount_pct,
    "counterparty.is_new": _cp_is_new,
    "counterparty.first_seen_days": _cp_first_seen_days,
    "counterparty.confirmed_fraud": _cp_confirmed_fraud,
    "counterparty.mins_since_beneficiary_add": _cp_mins_since_beneficiary_add,
}


def is_known_keyword(name: str) -> bool:
    return name in BUILTINS or name in FEATURES or name.startswith("event.")


def make_lookup(event: dict, history: list, ctx: dict):
    """A memoised fact lookup for one event. Unknown names read as MISSING."""
    cache: dict = {}

    def lookup(name):
        if not isinstance(name, str):
            return MISSING
        if name not in cache:
            if name.startswith("event."):
                cache[name] = get_path(event, name[len("event."):])
            elif name in BUILTINS:
                cache[name] = BUILTINS[name](event, history, ctx)
            elif name in FEATURES:
                cache[name] = compute_feature(name, event, history)
            else:
                cache[name] = MISSING
        return cache[name]

    return lookup
