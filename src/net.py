"""Polite, cached, retrying HTTP GET that only talks to allowlisted hosts.

Safety (CLAUDE.md): this module must never contact a phishing host. Every request, including
each redirect hop, is checked against `allowed_hosts` before it is sent. Logs name the host and
cache key, never the full URL.
"""

import hashlib
import json
import math
import os
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

from src.log import get_logger

RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
_READ_CHUNK = 1 << 16
_last_slot: dict[str, float] = {}
_slot_lock = threading.Lock()
log = get_logger("net")


class HostNotAllowedError(ValueError):
    """The URL's host is not in the allowlist."""


class FetchError(RuntimeError):
    """The request failed for good (non-retryable status, or retries exhausted)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class _TotalLimitExceededError(TimeoutError):
    pass


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def host_allowed(url: str, allowed_hosts: Sequence[str]) -> bool:
    """True if the host equals an allowed host or is a subdomain of one (dot boundary)."""
    host = _host(url)
    return bool(host) and any(host == h or host.endswith("." + h) for h in allowed_hosts)


def cache_key(url: str, headers: Mapping[str, str] | None) -> str:
    """sha256 of the URL plus request headers that change the response (User-Agent excluded)."""
    keyed = sorted((k.lower(), v) for k, v in (headers or {}).items() if k.lower() != "user-agent")
    return hashlib.sha256(json.dumps([url, keyed]).encode()).hexdigest()


def _wait_for_slot(host: str, rate: float) -> None:
    """Reserve the next request slot for `host` at most `rate` per second, then sleep until it."""
    gap = 1.0 / rate
    with _slot_lock:
        now = time.monotonic()
        slot = max(now, _last_slot.get(host, -math.inf) + gap)
        _last_slot[host] = slot
    if slot > now:
        time.sleep(slot - now)


def _retry_after(resp: requests.Response) -> float | None:
    value = resp.headers.get("Retry-After", "")
    return float(value) if value.strip().isdigit() else None


def _fetch_once(
    url: str,
    *,
    rate: float,
    timeout: float,
    total_limit: float,
    allowed_hosts: Sequence[str],
    max_redirects: int,
    headers: Mapping[str, str] | None,
) -> tuple[int, bytes | None, float | None]:
    """One attempt: (status, body or None if retryable, Retry-After seconds)."""
    current = url
    for _ in range(max_redirects + 1):
        if not host_allowed(current, allowed_hosts):
            raise HostNotAllowedError(f"host not allowed: {_host(current)!r}")
        _wait_for_slot(_host(current), rate)
        start = time.monotonic()
        with requests.get(
            current,
            headers=dict(headers or {}),
            timeout=timeout,
            stream=True,
            allow_redirects=False,
        ) as resp:
            if resp.is_redirect:
                current = urljoin(current, resp.headers["Location"])
                continue
            if resp.status_code in RETRY_STATUS:
                return resp.status_code, None, _retry_after(resp)
            if resp.status_code >= 400:
                raise FetchError(
                    f"HTTP {resp.status_code} from {_host(current)}", status=resp.status_code
                )
            chunks = []
            while chunk := resp.raw.read1(_READ_CHUNK, decode_content=True):
                chunks.append(chunk)
                if time.monotonic() - start > total_limit:
                    raise _TotalLimitExceededError(f"exceeded total limit {total_limit}s")
            if time.monotonic() - start > total_limit:
                raise _TotalLimitExceededError(f"exceeded total limit {total_limit}s")
            return resp.status_code, b"".join(chunks), None
    raise FetchError(f"more than {max_redirects} redirects from {_host(url)}")


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def get(
    url: str,
    *,
    rate: float,
    retries: int,
    backoff_base: float,
    timeout: float,
    total_limit: float,
    cache: str | Path | None,
    allowed_hosts: Sequence[str],
    max_redirects: int,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """GET `url` and return the body, served from `cache` when present (None disables caching).

    `timeout` bounds each socket wait, `total_limit` bounds one whole attempt. Retries with
    exponential backoff (`backoff_base * 2**attempt`, or Retry-After when given) on 429/5xx,
    connection errors and timeouts. Other 4xx statuses and disallowed hosts raise at once.
    """
    if not host_allowed(url, allowed_hosts):
        raise HostNotAllowedError(f"host not allowed: {_host(url)!r}")
    key = cache_key(url, headers)
    cache_path = Path(cache) / key[:2] / key if cache is not None else None
    if cache_path is not None and cache_path.exists():
        return cache_path.read_bytes()

    attempt = 0
    while True:
        retry_after = None
        try:
            status, body, retry_after = _fetch_once(
                url,
                rate=rate,
                timeout=timeout,
                total_limit=total_limit,
                allowed_hosts=allowed_hosts,
                max_redirects=max_redirects,
                headers=headers,
            )
            if body is not None:
                if cache_path is not None:
                    _write_atomic(cache_path, body)
                return body
            reason = f"HTTP {status}"
        except (requests.ConnectionError, requests.Timeout, _TotalLimitExceededError) as exc:
            reason = type(exc).__name__
        if attempt >= retries:
            raise FetchError(
                f"{_host(url)} key={key[:12]}: gave up after {attempt + 1} attempts ({reason})"
            )
        delay = max(retry_after or 0.0, backoff_base * 2**attempt)
        log.warning(
            "retry %d/%d host=%s key=%s in %.2fs (%s)",
            attempt + 1,
            retries,
            _host(url),
            key[:12],
            delay,
            reason,
        )
        time.sleep(delay)
        attempt += 1
