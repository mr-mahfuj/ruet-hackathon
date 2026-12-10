"""Request validation for POST /decide (SPEC §§7, 8.4).

validate_event() checks the event on its own and returns an error code or None.
validate_against_night() checks it against the night's accounts.
Check order (DECISIONS.md D-03): type, missing fields, invalid fields,
then UNKNOWN_SESSION and UNKNOWN_ACCOUNT in the route.
"""

import re
from datetime import date, datetime

EVENT_TYPES = {
    "ANALYST_VERDICT",
    "BENEFICIARY_ADD",
    "BILL_PAY",
    "CARD_TXN",
    "DEVICE_CHANGE",
    "LOGIN",
    "MFS_CASHOUT",
    "PASSWORD_RESET",
    "REMITTANCE_IN",
    "RULES_UPDATE",
    "SALARY_CREDIT",
    "SESSION_END",
    "SESSION_START",
    "SIM_SWAP",
    "TRANSFER",
}
MONEY_TYPES = {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY", "SALARY_CREDIT", "REMITTANCE_IN"}

RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}
SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}

TS_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+06:00$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Field checks. Each spec is (path, check). Paths are dotted; the check names a type.
CUSTOMER = [
    ("customer", "object"),
    ("customer.id", "str"),
    ("customer.segment", "segment"),
    ("customer.age_band", "age_band"),
    ("customer.account_age_days", "count"),
    ("customer.last_active_days", "count"),
    ("customer.avg_monthly_out", "count"),
    ("customer.home_geo", "str"),
]
MONEY = [("account_id", "str"), ("amount", "amount")]

TYPE_FIELDS = {
    "ANALYST_VERDICT": [("ref_seq", "seq"), ("verdict", "verdict")],
    "BENEFICIARY_ADD": CUSTOMER
    + [
        ("beneficiary", "object"),
        ("beneficiary.account_id", "str"),
        ("beneficiary.bank", "str"),
        ("beneficiary.name", "str"),
    ],
    "BILL_PAY": CUSTOMER + MONEY + [("biller_category", "str")],
    "CARD_TXN": CUSTOMER
    + MONEY
    + [
        ("card_id", "str"),
        ("merchant", "object"),
        ("merchant.id", "str"),
        ("merchant.category", "str"),
        ("merchant.country", "str"),
        ("entry_mode", "entry_mode"),
    ],
    "DEVICE_CHANGE": CUSTOMER + [("old_device_id", "str"), ("new_device_id", "str")],
    "LOGIN": CUSTOMER + [("device_id", "str"), ("geo", "str"), ("success", "bool")],
    "MFS_CASHOUT": CUSTOMER + MONEY + [("agent_id", "str"), ("geo", "str")],
    "PASSWORD_RESET": CUSTOMER + [("device_id", "str"), ("method", "str")],
    "REMITTANCE_IN": CUSTOMER + MONEY + [("source_country", "str")],
    "RULES_UPDATE": [("rules", "object")],
    "SALARY_CREDIT": CUSTOMER + MONEY + [("source", "str")],
    "SESSION_END": [],
    "SESSION_START": [
        ("config", "object"),
        ("config.night_start", "ts"),
        ("config.night_end", "ts"),
        ("config.hold_capacity_per_hour", "count"),
        ("config.gap_timeout_ms", "count"),
        ("config.accounts", "accounts"),
        ("config.rules", "object"),
    ],
    "SIM_SWAP": CUSTOMER,
    "TRANSFER": CUSTOMER
    + MONEY
    + [
        ("rail", "rail"),
        ("device_id", "str"),
        ("geo", "str"),
        ("counterparty", "object"),
        ("counterparty.account_id", "str"),
        ("counterparty.bank", "str"),
        ("counterparty.name", "str"),
    ],
}
ENVELOPE = [("session_id", "str"), ("seq", "seq"), ("ts", "ts"), ("received_at", "ts")]

_ABSENT = object()


def _get(event, path):
    node = event
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return _ABSENT
        node = node[part]
    return node


def _is_int(v):
    return type(v) is int


def _valid_ts(v):
    if not isinstance(v, str) or not TS_PATTERN.match(v):
        return False
    try:
        datetime.fromisoformat(v)
    except ValueError:
        return False
    return True


def _valid_accounts(v):
    if not isinstance(v, list):
        return False
    for item in v:
        if not isinstance(item, dict):
            return False
        if not isinstance(item.get("account_id"), str) or not isinstance(item.get("customer_id"), str):
            return False
        if not _is_int(item.get("balance")) or item["balance"] < 0:
            return False
    return True


CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "str": lambda v: isinstance(v, str),
    "bool": lambda v: type(v) is bool,
    "count": lambda v: _is_int(v) and v >= 0,
    "seq": lambda v: _is_int(v) and v >= 1,
    "amount": lambda v: _is_int(v) and v > 0,
    "ts": _valid_ts,
    "rail": lambda v: v in RAILS if isinstance(v, str) else False,
    "entry_mode": lambda v: v in ENTRY_MODES if isinstance(v, str) else False,
    "verdict": lambda v: v in VERDICTS if isinstance(v, str) else False,
    "segment": lambda v: v in SEGMENTS if isinstance(v, str) else False,
    "age_band": lambda v: v in AGE_BANDS if isinstance(v, str) else False,
    "accounts": _valid_accounts,
}


def validate_event(event: dict):
    """Return an error code for problems visible in the event alone, or None."""
    event_type = event.get("type")
    if event_type is None:
        return "MISSING_FIELD"
    if not isinstance(event_type, str):
        return "INVALID_FIELD"
    if event_type not in EVENT_TYPES:
        return "UNKNOWN_TYPE"

    fields = ENVELOPE + TYPE_FIELDS[event_type]
    for path, _check in fields:
        value = _get(event, path)
        if value is _ABSENT or value is None:
            return "MISSING_FIELD"
    if event_type == "TRANSFER" and "first_seen" not in event["counterparty"]:
        return "MISSING_FIELD"  # SPEC §7.6: the key itself is required, its value may be null

    for path, check in fields:
        if not CHECKS[check](_get(event, path)):
            return "INVALID_FIELD"
    if event_type in ("TRANSFER", "MFS_CASHOUT"):
        memo = event.get("memo")
        if memo is not None and not isinstance(memo, str):
            return "INVALID_FIELD"
    if event_type == "TRANSFER":
        first_seen = event["counterparty"]["first_seen"]
        if first_seen is not None:
            if not isinstance(first_seen, str) or not DATE_PATTERN.match(first_seen):
                return "INVALID_FIELD"
            try:
                date.fromisoformat(first_seen)
            except ValueError:
                return "INVALID_FIELD"
    # SPEC §7.2: received_at is never earlier than ts.
    if datetime.fromisoformat(event["received_at"]) < datetime.fromisoformat(event["ts"]):
        return "INVALID_FIELD"
    return None


def validate_against_night(event: dict, accounts: dict):
    """UNKNOWN_ACCOUNT checks (SPEC §8.4). `accounts` is the night's account table."""
    event_type = event["type"]
    if event_type not in MONEY_TYPES:
        return None
    if event["account_id"] not in accounts:
        return "UNKNOWN_ACCOUNT"
    if event_type == "TRANSFER" and event["rail"] == "INTERNAL":
        if event["counterparty"]["account_id"] not in accounts:
            return "UNKNOWN_ACCOUNT"
    return None
