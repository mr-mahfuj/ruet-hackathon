"""Shared helpers for /decide tests: an ASGI client and a stub rule compiler."""

import asyncio
import json

from src.main import app
from src.modules.decide import decide_repo, decide_service
from tests.rules.test_engine import R2


async def post(payload, raw: bytes = None):
    """POST /decide straight into the ASGI app. Returns (status, body)."""
    body = raw if raw is not None else json.dumps(payload).encode("utf-8")
    sent = False
    messages = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/decide",
        "raw_path": b"/decide",
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
    }
    await app(scope, receive, send)
    start = next(m for m in messages if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return start["status"], json.loads(data)


COMPILED_BY_ID = {rule["id"]: rule for rule in R2["rules"]}


def stub_compile(ruleset, budget_s=None):
    """Compile by rule id from known compiled rules; raise for unknown ids."""
    from src.modules.rules.rules_service import CompilationFailed

    rules = []
    for rule in ruleset["rules"]:
        entry = {"id": rule["id"], "priority": rule["priority"], "enabled": rule["enabled"]}
        if rule["enabled"]:
            if rule["id"] not in COMPILED_BY_ID:
                raise CompilationFailed("unknown rule in stub")
            known = COMPILED_BY_ID[rule["id"]]
            entry.update(when=known["when"], then=known["then"], stop=known["stop"])
        rules.append(entry)
    return {"version": ruleset.get("version"), "default": ruleset["default"], "rules": rules}


def use_stub_compiler(monkeypatch):
    decide_repo.reset()
    monkeypatch.setattr(decide_service, "compile_ruleset", stub_compile)
