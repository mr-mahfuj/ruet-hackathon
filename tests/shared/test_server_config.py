import pytest

from src.shared.config.server import get_server_port


def test_missing_port_uses_local_default(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)
    assert get_server_port() == 8000


@pytest.mark.parametrize(("value", "expected"), [("", 8000), ("1", 1), ("8123", 8123), ("65535", 65535)])
def test_configured_port(monkeypatch, value, expected):
    monkeypatch.setenv("PORT", value)
    assert get_server_port() == expected


@pytest.mark.parametrize("value", ["0", "-1", "65536", "abc", "1.5"])
def test_invalid_port(monkeypatch, value):
    monkeypatch.setenv("PORT", value)
    with pytest.raises(SystemExit, match="PORT must be an integer from 1 to 65535"):
        get_server_port()
