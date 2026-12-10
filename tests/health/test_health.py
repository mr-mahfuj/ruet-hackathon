import asyncio
import json
from pathlib import Path

import pytest

from src.main import app


CASES = json.loads(Path(__file__).with_name("cases.practice.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=[case["requirement"] for case in CASES])
def test_health(case):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": case["method"],
        "scheme": "http",
        "path": case["path"],
        "query_string": b"",
        "headers": [],
    }
    asyncio.run(asyncio.wait_for(app(scope, receive, send), timeout=5))

    response_start, response_body = messages
    assert response_start["status"] == case["status"]
    assert dict(response_start["headers"])[b"content-type"].decode() == case["content_type"]
    assert json.loads(response_body["body"]) == case["body"]
