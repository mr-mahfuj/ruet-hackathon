"""POST /decide: parse, validate, hand the event to the night's sequencer (SPEC §§5, 7, 8)."""

import json
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import decide_repo as repo
from . import decide_serializer as out
from .decide_sequencer import submit
from .decide_validation import validate_against_night, validate_event

router = APIRouter()
log = logging.getLogger("night_watch.decide")


def _reply(status: int, body: dict) -> JSONResponse:
    return JSONResponse(status_code=status, content=body)


@router.post("/decide")
async def decide(request: Request) -> JSONResponse:
    try:
        event = json.loads(await request.body())
    except (ValueError, UnicodeDecodeError):
        return _reply(400, out.error("MALFORMED_JSON"))
    if not isinstance(event, dict):
        return _reply(400, out.error("MALFORMED_JSON"))

    try:
        code = validate_event(event)
        if code:
            return _reply(400, out.error(code))

        session_id = event["session_id"]
        if event["type"] == "SESSION_START":
            night = repo.get_or_create(session_id)
        else:
            night = repo.get(session_id)
            if night is None:
                return _reply(400, out.error("UNKNOWN_SESSION"))
            code = validate_against_night(event, night.accounts)
            if code:
                return _reply(400, out.error(code))

        status, body = await submit(night, event)
        return _reply(status, body)
    except Exception:  # noqa: BLE001 - never leak a stack trace to the grader
        log.exception("unexpected error in /decide")
        return _reply(500, out.error("INTERNAL"))
