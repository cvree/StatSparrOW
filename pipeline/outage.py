"""outage.py: tell "the source is down" from "our reader is broken".

A feed that answers 429 or 503, or does not answer, is someone else's bad
minute: the fetchers wait and retry, then exit with EXIT_DOWN. The workflow
keeps the last good file, and .github/scripts/source-down.sh turns the run
red only when it lasts. Every other error (404, a page that no longer
parses) is ours to fix and fails at once.
"""
from __future__ import annotations

import sys
import time
import urllib.error

EXIT_DOWN = 75   # EX_TEMPFAIL
WAITS = (15, 45, 120)
MAX_WAIT = 180


def is_down(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 429) or exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError))


def wait_for(exc: BaseException, attempt: int) -> float:
    """Seconds before the next try: what the server asks for, within reason."""
    asked = exc.headers.get("Retry-After") if isinstance(exc, urllib.error.HTTPError) and exc.headers else None
    base = WAITS[min(attempt, len(WAITS) - 1)]
    return min(MAX_WAIT, max(base, int(asked))) if asked and asked.isdigit() else base


def retry(call, name: str, sleep=None):
    for attempt in range(len(WAITS) + 1):
        try:
            return call()
        except Exception as exc:  # noqa: BLE001
            if attempt == len(WAITS) or not is_down(exc):
                raise
            wait = wait_for(exc, attempt)
            print(f"[{name}] {type(exc).__name__}: {exc}; retrying in {wait:.0f} s", file=sys.stderr)
            (sleep or time.sleep)(wait)
