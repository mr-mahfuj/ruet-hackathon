"""Put each night back in seq order (SPEC §§6, 6.2, 8.4).

- A stored seq: same payload -> the stored answer again; other payload -> 409 PAYLOAD_MISMATCH.
- A seq the night already moved past without it -> 409 STALE_SEQ.
- The next seq is processed at once, followed by every waiting event that is now in turn.
- A later seq waits. If the missing seq has not arrived gap_timeout_ms after the gap was
  first seen, its slot is given up and the night moves on.
"""

import asyncio
import json
import logging
import time

from . import decide_serializer as out
from .decide_service import process

log = logging.getLogger("night_watch.decide")


def payload_key(event: dict) -> str:
    # received_at is network timing, not part of the event (SPEC §7.2).
    return json.dumps({k: v for k, v in event.items() if k != "received_at"}, sort_keys=True)


async def _process_safely(night, event):
    try:
        return await process(night, event, night.arrived.pop(event["seq"], time.monotonic()))
    except Exception:  # noqa: BLE001 - one bad event must not stall the night
        log.exception("processing failed: session %s seq %s", night.session_id, event.get("seq"))
        return 500, out.error("INTERNAL")


async def _drain(night):
    """Process waiting events while the next one is in turn. Lock held."""
    progressed = False
    while night.next_seq in night.waiting:
        event = night.waiting.pop(night.next_seq)
        status, body = await _process_safely(night, event)
        night.stored[event["seq"]] = (status, body, payload_key(event))
        night.next_seq += 1
        progressed = True
    if progressed:
        night.gap_since = time.monotonic()
        night.changed.notify_all()


async def _watch_gap(night):
    """Give up a missing seq once it has been missing for the gap timeout."""
    try:
        while True:
            async with night.changed:
                if not night.waiting:
                    return
                elapsed = time.monotonic() - night.gap_since
                if elapsed >= night.gap_timeout_s:
                    night.given_up.add(night.next_seq)
                    night.next_seq += 1
                    night.gap_since = time.monotonic()
                    await _drain(night)
                    night.changed.notify_all()
                    continue
                delay = night.gap_timeout_s - elapsed
            await asyncio.sleep(delay)
    finally:
        night.gap_task = None


async def submit(night, event: dict):
    """Return (status, body) for a validated event of this night."""
    seq = event["seq"]
    key = payload_key(event)
    async with night.changed:
        if seq in night.stored:
            status, body, stored_key = night.stored[seq]
            if stored_key != key:
                return 409, out.error("PAYLOAD_MISMATCH")
            return status, body
        if seq < night.next_seq:
            return 409, out.error("STALE_SEQ")
        if seq in night.waiting:
            if payload_key(night.waiting[seq]) != key:
                return 409, out.error("PAYLOAD_MISMATCH")
        else:
            if not night.waiting:
                night.gap_since = time.monotonic()
            night.waiting[seq] = event
            night.arrived[seq] = time.monotonic()

        await _drain(night)
        if night.waiting and night.gap_task is None:
            night.gap_task = asyncio.create_task(_watch_gap(night))
        while seq not in night.stored:
            await night.changed.wait()
        status, body, _ = night.stored[seq]
        return status, body
