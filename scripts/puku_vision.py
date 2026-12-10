#!/usr/bin/env python3
"""Describe an image (or answer a question about it) with the Puku AI gateway.

The gateway is Anthropic Messages API compatible, so this uses only the
standard library -- no extra dependencies.

Usage:
    python scripts/puku_vision.py photo.jpg
    python scripts/puku_vision.py receipt.png -p "What is the total amount?"
    python scripts/puku_vision.py diagram.webp -p "List every label" --json

The API key is read from the PUKU_API_KEY environment variable, falling back
to a .env file next to this script, its parent, or the current directory.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = "https://api.sdk.puku.sh"
DEFAULT_MODEL = "puku-ai-2.8"
DEFAULT_PROMPT = (
    "Describe this image in detail. Cover the main subject, any visible text "
    "(transcribe it exactly), the dominant colors, the objects present, and "
    "how they are arranged."
)
# Cloudflare in front of the gateway rejects requests without a normal
# User-Agent (HTTP 403, "error code: 1010"), so always send one.
USER_AGENT = "curl/8.5.0"

# Puku expects one of these; sniff the real type rather than trusting the suffix.
_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


class PukuError(RuntimeError):
    """Raised when the gateway cannot answer."""


def load_env() -> None:
    """Load PUKU_* settings from the first .env found; real env vars win."""
    here = Path(__file__).resolve()
    for directory in (here.parent, here.parent.parent, Path.cwd()):
        env_file = directory / ".env"
        if not env_file.is_file():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, _, value = line.partition("=")
            name = name.strip()
            if name.startswith("PUKU_"):
                os.environ.setdefault(name, value.strip().strip("'\""))
        break


def api_key() -> str:
    return os.environ.get("PUKU_API_KEY", "").strip()


def base_url() -> str:
    return os.environ.get("PUKU_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def default_model() -> str:
    return os.environ.get("PUKU_MODEL", DEFAULT_MODEL)


def image_media_type(path: Path) -> str:
    with path.open("rb") as handle:
        head = handle.read(16)
    for magic, media_type in _MAGIC:
        if head.startswith(magic):
            return media_type
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    guessed, _ = mimetypes.guess_type(path.name)
    if guessed and guessed.startswith("image/"):
        return guessed
    raise PukuError(f"Unsupported image type for {path.name}; use PNG, JPEG, GIF or WebP.")


def describe_image(
    image_path: str | os.PathLike[str],
    prompt: str = DEFAULT_PROMPT,
    model: str | None = None,
    max_tokens: int = 1024,
    timeout: float = 180.0,
) -> dict:
    """Send one image plus a prompt to Puku and return the raw JSON response."""
    path = Path(image_path)
    if not path.is_file():
        raise PukuError(f"No such file: {path}")

    key = api_key()
    if not key:
        raise PukuError(
            "PUKU_API_KEY is not set. Export it or put it in a .env file."
        )

    endpoint = f"{base_url()}/v1/messages"

    size = path.stat().st_size
    if size > 5 * 1024 * 1024:
        print(f"warning: {path.name} is {size / 1_048_576:.1f} MB; the gateway may reject it.",
              file=sys.stderr)

    payload = {
        "model": model or default_model(),
        "max_tokens": max_tokens,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": image_media_type(path),
                            "data": base64.b64encode(path.read_bytes()).decode("ascii"),
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }

    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "user-agent": USER_AGENT,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:500]
        hints = {
            401: "the API key was rejected",
            403: "forbidden (Cloudflare UA block or key disabled)",
            404: "the endpoint or model does not exist",
            413: "the image is too large",
            429: "rate limit or quota exceeded",
            500: "the gateway failed to process the request",
        }
        hint = hints.get(exc.code, "unexpected error")
        raise PukuError(f"Puku returned HTTP {exc.code} ({hint}): {body}") from exc
    except urllib.error.URLError as exc:
        raise PukuError(f"Could not reach {endpoint}: {exc.reason}") from exc


def text_of(response: dict) -> str:
    """Join the text blocks, ignoring the thinking/tool blocks."""
    return "\n".join(
        block.get("text", "")
        for block in response.get("content", [])
        if block.get("type") == "text"
    ).strip()


def main(argv: list[str] | None = None) -> int:
    load_env()
    parser = argparse.ArgumentParser(
        description="Describe an image or answer a question about it using Puku AI."
    )
    parser.add_argument("image", help="path to a PNG, JPEG, GIF or WebP file")
    parser.add_argument(
        "-p", "--prompt", default=DEFAULT_PROMPT,
        help="question or instruction for the model",
    )
    parser.add_argument(
        "-m", "--model", default=default_model(),
        help="model id (default: PUKU_MODEL or puku-ai-2.8)",
    )
    parser.add_argument("-t", "--max-tokens", type=int, default=1024)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--json", action="store_true", help="print the raw JSON response")
    args = parser.parse_args(argv)

    try:
        response = describe_image(
            args.image,
            prompt=args.prompt,
            model=args.model,
            max_tokens=args.max_tokens,
            timeout=args.timeout,
        )
    except PukuError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(response, indent=2))
    else:
        print(text_of(response))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
