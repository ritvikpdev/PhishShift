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
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
import urllib3.exceptions

from src.config import repo_path
from src.log import get_logger

RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
THROTTLE_STATUS = frozenset({429, 503})
_READ_CHUNK = 1 << 16
_last_slot: dict[str, float] = {}
_host_gap: dict[str, float] = {}
_slot_lock = threading.Lock()
log = get_logger("net")
#: Process-wide counters: network requests, cache hits, retries, bytes received.
STATS: Counter = Counter()


class HostNotAllowedError(ValueError):
    """The URL's host is not in the allowlist."""


class FetchError(RuntimeError):
    """The request failed for good (non-retryable status, or retries exhausted)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class _TotalLimitExceededError(TimeoutError):
    pass


# Reading resp.raw directly surfaces urllib3's own errors (dropped connection mid-body, read
# timeout), which requests would otherwise wrap; all of them are transient.
_RETRYABLE_ERRORS = (
    requests.ConnectionError,
    requests.Timeout,
    urllib3.exceptions.ProtocolError,
    urllib3.exceptions.ReadTimeoutError,
    _TotalLimitExceededError,
)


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


def host_gap(host: str, rate: float) -> float:
    """Current minimum seconds between requests to `host` (1 / rate unless slowed down)."""
    return max(1.0 / rate, _host_gap.get(host, 0.0))


def _adjust_gap(host: str, rate: float, factor: float, max_gap: float) -> None:
    """Scale the host's gap by `factor`, kept within [1 / rate, max_gap]."""
    with _slot_lock:
        _host_gap[host] = min(max_gap, max(1.0 / rate, host_gap(host, rate) * factor))


def _wait_for_slot(host: str, rate: float) -> None:
    """Reserve the next request slot for `host` (at the host's current gap), then sleep until it."""
    with _slot_lock:
        gap = host_gap(host, rate)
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
        STATS["network"] += 1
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
            body = b"".join(chunks)
            STATS["bytes"] += len(body)
            return resp.status_code, body, None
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
    slowdown: float = 1.0,
    recovery: float = 1.0,
    max_gap: float = math.inf,
) -> bytes:
    """GET `url` and return the body, served from `cache` when present (None disables caching).

    `timeout` bounds each socket wait, `total_limit` bounds one whole attempt. Retries with
    exponential backoff (`backoff_base * 2**attempt`, or Retry-After when given) on 429/5xx,
    connection errors and timeouts. Other 4xx statuses and disallowed hosts raise at once.
    Adaptive politeness: a 429/503 multiplies the host's request gap by `slowdown` (up to
    `max_gap` seconds); each success multiplies it by `recovery` (down to 1 / rate). The
    defaults (1.0, 1.0) keep a fixed rate.
    """
    if not host_allowed(url, allowed_hosts):
        raise HostNotAllowedError(f"host not allowed: {_host(url)!r}")
    key = cache_key(url, headers)
    cache_path = Path(cache) / key[:2] / key if cache is not None else None
    if cache_path is not None and cache_path.exists():
        STATS["cache_hit"] += 1
        return cache_path.read_bytes()

    host = _host(url)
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
                _adjust_gap(host, rate, recovery, max_gap)
                if cache_path is not None:
                    _write_atomic(cache_path, body)
                return body
            if status in THROTTLE_STATUS:
                _adjust_gap(host, rate, slowdown, max_gap)
            reason = f"HTTP {status}"
        except _RETRYABLE_ERRORS as exc:
            reason = type(exc).__name__
        if attempt >= retries:
            raise FetchError(
                f"{_host(url)} key={key[:12]}: gave up after {attempt + 1} attempts ({reason})"
            )
        delay = max(retry_after or 0.0, backoff_base * 2**attempt)
        log.warning(
            "retry %d/%d host=%s key=%s in %.2fs (%s; host gap %.2fs)",
            attempt + 1,
            retries,
            host,
            key[:12],
            delay,
            reason,
            host_gap(host, rate),
        )
        STATS["retry"] += 1
        time.sleep(delay)
        attempt += 1


def fetch(
    url: str,
    cfg: dict,
    *,
    cache: str | Path | None = None,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """`get` with every network setting taken from `cfg["network"]` (User-Agent included)."""
    n = cfg["network"]
    return get(
        url,
        rate=n["rate_per_sec"],
        retries=n["max_retries"],
        backoff_base=n["backoff_base_sec"],
        timeout=n["timeout_sec"],
        total_limit=n["total_limit_sec"],
        cache=cache,
        allowed_hosts=n["allowed_hosts"],
        max_redirects=n["max_redirects"],
        headers={"User-Agent": n["user_agent"], **(headers or {})},
        slowdown=n["slowdown_factor"],
        recovery=n["recovery_factor"],
        max_gap=n["max_gap_sec"],
    )


def download_file(url: str, dest: str | Path, cfg: dict) -> Path:
    """Fetch `url` into `dest` once (skipped when `dest` exists; no HTTP cache copy)."""
    dest = repo_path(dest)
    if dest.exists():
        log.info("exists, not downloading: %s", dest.name)
        return dest
    _write_atomic(dest, fetch(url, cfg, cache=None))
    log.info("downloaded %s (%d bytes) from %s", dest.name, dest.stat().st_size, _host(url))
    return dest
