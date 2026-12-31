"""The one door to the network for `corpus/`: polite, retrying GETs.

Everything else in `corpus/` takes an `Http`, so tests pass a fake and no
test touches the network.
"""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Mapping, Protocol

__all__ = ["Http", "HttpError", "PoliteHttp"]

USER_AGENT = "dtacheck-corpus (research; https://github.com/andreasadl-oss/paper-checker)"


class HttpError(RuntimeError):
    """A request that failed for good: `status` is the HTTP status, or None
    when no response came."""

    def __init__(self, url: str, status: int | None, reason: str):
        super().__init__(f"GET {url} failed: {status or ''} {reason}".strip())
        self.url, self.status = url, status


class Http(Protocol):
    def get(self, url: str, params: Mapping[str, str | int] | None = None) -> bytes: ...


class PoliteHttp:
    """urllib with a minimum gap between requests and a few retries, with
    backoff, on 429, 5xx and network errors. A 404 is not retried. A
    Retry-After in seconds (429, 503) is waited out, up to `max_wait`."""

    def __init__(
        self,
        min_interval: float = 0.2,
        retries: int = 4,
        timeout: float = 60.0,
        max_wait: float = 300.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.min_interval, self.retries, self.timeout = min_interval, retries, timeout
        self.max_wait = max_wait
        self._sleep, self._clock = sleep, clock
        self._last = float("-inf")

    def _wait(self) -> None:
        gap = self._clock() - self._last
        if gap < self.min_interval:
            self._sleep(self.min_interval - gap)
        self._last = self._clock()

    def get(self, url: str, params: Mapping[str, str | int] | None = None) -> bytes:
        full = f"{url}?{urllib.parse.urlencode(params)}" if params else url
        request = urllib.request.Request(full, headers={"User-Agent": USER_AGENT})
        for attempt in range(self.retries + 1):
            self._wait()
            backoff = 2.0 ** attempt
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body: bytes = response.read()
                    return body
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500 or attempt == self.retries:
                    raise HttpError(full, e.code, str(e.reason)) from e
                backoff = max(backoff, min(_retry_after(e), self.max_wait))
            except (OSError, http.client.HTTPException) as e:
                if attempt == self.retries:
                    raise HttpError(full, None, str(e)) from e
            self._sleep(backoff)
        raise AssertionError("unreachable")


def _retry_after(e: urllib.error.HTTPError) -> float:
    """The server's Retry-After in seconds, or 0 if it gave none (or a date)."""
    value = e.headers.get("Retry-After") if e.headers is not None else None
    try:
        return max(0.0, float(value)) if value is not None else 0.0
    except ValueError:
        return 0.0
