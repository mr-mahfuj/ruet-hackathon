import asyncio
import json

from src.main import app


def test_health_returns_ok():
    """R-01 requires a JSON 200 response from GET /health."""
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/health",
        "query_string": b"",
        "headers": [],
    }
    asyncio.run(asyncio.wait_for(app(scope, receive, send), timeout=5))

    response_start, response_body = messages
    assert response_start["status"] == 200
    assert dict(response_start["headers"])[b"content-type"] == b"application/json"
    assert json.loads(response_body["body"]) == {"status": "ok"}
