"""Minimal standard-library JSON HTTP helper for engine adapters."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from genesis.engine.base import EngineError


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    """Send a JSON POST request and return the decoded JSON response."""
    request_headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        request_headers.update(headers)

    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=request_headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise EngineError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise EngineError(f"Network error contacting {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise EngineError(f"Invalid JSON returned by {url}: {exc}") from exc
