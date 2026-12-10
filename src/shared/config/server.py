import os


def get_server_port() -> int:
    value = os.environ.get("PORT") or "8000"
    error = "PORT must be an integer from 1 to 65535"
    try:
        port = int(value)
    except ValueError:
        raise SystemExit(error) from None

    if not 1 <= port <= 65535:
        raise SystemExit(error)

    return port
