"""In-memory state for every night (DECISIONS.md D-04).

One Night per session_id. All changes to a Night happen while holding its
lock (night.changed is a Condition built on that lock). The service must run
as a single worker process, because this state lives in that process.
"""

import asyncio


class Night:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.config: dict = {}
        self.gap_timeout_s = 1.5  # SPEC §6.2 default; replaced by config.gap_timeout_ms
        self.hold_capacity = 0
        self.accounts: dict = {}  # account_id -> {"customer_id", "available", "frozen"}
        self.ruleset_task = None  # asyncio.Task -> compiled ruleset in force for later events
        self.last_ready = None  # last compiled ruleset, used if a compile is late
        self.next_seq = 1
        self.stored: dict = {}  # seq -> (status, body, payload_key)
        self.waiting: dict = {}  # seq -> event that arrived before its turn
        self.arrived: dict = {}  # seq -> monotonic arrival time (for the 8 s limit)
        self.given_up: set = set()
        self.gap_since = 0.0  # monotonic time the current gap was first seen
        self.gap_task = None
        self.history: list = []  # processed valid events, in seq order
        self.events_by_seq: dict = {}
        self.open_holds: dict = {}  # seq -> {"account_id", "amount", "internal_to"}
        self.holds_per_hour: dict = {}  # Dhaka "YYYY-MM-DDTHH" -> final HOLDs used
        self.confirmed_fraud_payees: set = set()
        self.lock = asyncio.Lock()
        self.changed = asyncio.Condition(self.lock)


_nights: dict = {}


def get(session_id: str):
    return _nights.get(session_id)


def get_or_create(session_id: str) -> Night:
    night = _nights.get(session_id)
    if night is None:
        night = Night(session_id)
        _nights[session_id] = night
    return night


def reset() -> None:
    """Forget every night (tests only)."""
    _nights.clear()
