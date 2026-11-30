"""net.get against a local HTTP server on 127.0.0.1 (no external network)."""

import socketserver
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from src import net

ALLOWED = ["127.0.0.1"]
POLL_SEC = 0.02


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # HTTPServer.server_bind calls socket.getfqdn(), a reverse-DNS lookup that can stall ~30 s.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class _Handler(BaseHTTPRequestHandler):
    hits: Counter = Counter()

    def log_message(self, *args):  # keep test output quiet
        pass

    def _send(self, status, body=b"", headers=None):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path
        self.hits[path] += 1
        n = self.hits[path]
        if path == "/ok":
            self._send(200, b"hello")
        elif path == "/echo-range":
            self._send(206, self.headers.get("Range", "none").encode())
        elif path == "/flaky":
            self._send(503) if n <= 2 else self._send(200, b"finally")
        elif path == "/always503":
            self._send(503)
        elif path == "/missing":
            self._send(404)
        elif path == "/throttled":
            self._send(429, headers={"Retry-After": "0"}) if n == 1 else self._send(200, b"ok")
        elif path == "/redirect-ok":
            self._send(302, headers={"Location": "/ok"})
        elif path == "/redirect-out":
            self._send(302, headers={"Location": "http://phish.example.invalid/login"})
        elif path == "/truncated":
            if n == 1:  # promise 100 bytes, send 10, drop the connection
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b"x" * 10)
                self.close_connection = True
            else:
                self._send(200, b"complete")
        elif path == "/slow":
            self.send_response(200)
            self.send_header("Content-Length", "100000")
            self.end_headers()
            try:
                for _ in range(40):
                    self.wfile.write(b"x" * 100)
                    self.wfile.flush()
                    time.sleep(0.05)
            except BrokenPipeError, ConnectionResetError:
                pass
        else:
            self._send(404)


@pytest.fixture
def server():
    _Handler.hits = Counter()
    srv = _Server(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=srv.serve_forever, args=(POLL_SEC,), daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", _Handler.hits
    srv.shutdown()
    srv.server_close()


def _get(url, cache, **overrides):
    kwargs = dict(
        rate=1000.0,
        retries=3,
        backoff_base=0.01,
        timeout=2.0,
        total_limit=5.0,
        cache=cache,
        allowed_hosts=ALLOWED,
        max_redirects=5,
    )
    kwargs.update(overrides)
    return net.get(url, **kwargs)


def test_fetches_and_caches(server, tmp_path):
    base, hits = server
    assert _get(f"{base}/ok", tmp_path) == b"hello"
    assert _get(f"{base}/ok", tmp_path) == b"hello"
    assert hits["/ok"] == 1


def test_headers_are_part_of_cache_key(server, tmp_path):
    base, hits = server
    a = _get(f"{base}/echo-range", tmp_path, headers={"Range": "bytes=0-9"})
    b = _get(f"{base}/echo-range", tmp_path, headers={"Range": "bytes=10-19"})
    a2 = _get(f"{base}/echo-range", tmp_path, headers={"Range": "bytes=0-9", "User-Agent": "x"})
    assert (a, b, a2) == (b"bytes=0-9", b"bytes=10-19", b"bytes=0-9")
    assert hits["/echo-range"] == 2


def test_retries_5xx_then_succeeds(server, tmp_path):
    base, hits = server
    assert _get(f"{base}/flaky", tmp_path) == b"finally"
    assert hits["/flaky"] == 3


def test_gives_up_after_retries(server, tmp_path):
    base, hits = server
    with pytest.raises(net.FetchError, match="3 attempts"):
        _get(f"{base}/always503", tmp_path, retries=2)
    assert hits["/always503"] == 3
    assert not any(tmp_path.rglob("*/*"))  # failures are never cached


def test_client_error_is_not_retried(server, tmp_path):
    base, hits = server
    with pytest.raises(net.FetchError) as err:
        _get(f"{base}/missing", tmp_path)
    assert err.value.status == 404
    assert hits["/missing"] == 1


def test_429_honours_retry_after(server, tmp_path):
    base, hits = server
    assert _get(f"{base}/throttled", tmp_path) == b"ok"
    assert hits["/throttled"] == 2


def test_total_limit_stops_slow_download(server, tmp_path):
    base, _ = server
    t0 = time.monotonic()
    with pytest.raises(net.FetchError, match="TotalLimit"):
        _get(f"{base}/slow", tmp_path, total_limit=0.3, retries=0)
    assert time.monotonic() - t0 < 1.5


def test_disallowed_host_is_never_contacted(tmp_path):
    with pytest.raises(net.HostNotAllowedError):
        _get("http://phish.example.invalid/login", tmp_path)
    assert not any(tmp_path.iterdir())


def test_redirects_checked_against_allowlist(server, tmp_path):
    base, hits = server
    assert _get(f"{base}/redirect-ok", tmp_path) == b"hello"
    with pytest.raises(net.HostNotAllowedError):
        _get(f"{base}/redirect-out", tmp_path)
    assert hits["/redirect-out"] == 1


def test_rate_limit_spaces_requests(server):
    base, _ = server
    t0 = time.monotonic()
    for _ in range(3):
        _get(f"{base}/ok", None, rate=10.0)
    assert time.monotonic() - t0 >= 0.19


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://data.commoncrawl.org/x", True),
        ("https://commoncrawl.org/", True),
        ("https://COMMONCRAWL.ORG./x", True),
        ("https://evilcommoncrawl.org/x", False),
        ("https://commoncrawl.org.evil.example/x", False),
        ("not a url", False),
    ],
)
def test_host_allowed_suffix_match(url, ok):
    assert net.host_allowed(url, ["commoncrawl.org"]) is ok


def test_fetches_count_in_stats(server, tmp_path):
    base, _ = server
    before = net.STATS.copy()
    _get(f"{base}/ok", tmp_path)
    _get(f"{base}/ok", tmp_path)
    assert net.STATS["network"] - before["network"] == 1
    assert net.STATS["cache_hit"] - before["cache_hit"] == 1
    assert net.STATS["bytes"] - before["bytes"] == len(b"hello")


def _cfg():
    return {
        "network": {
            "rate_per_sec": 2.0,
            "max_retries": 4,
            "backoff_base_sec": 0.5,
            "timeout_sec": 7,
            "total_limit_sec": 9,
            "max_redirects": 3,
            "user_agent": "UA-test",
            "slowdown_factor": 2.0,
            "recovery_factor": 0.5,
            "max_gap_sec": 10.0,
            "allowed_hosts": ["example.org"],
        }
    }


def test_fetch_takes_settings_from_config(monkeypatch):
    seen = {}
    monkeypatch.setattr(net, "get", lambda url, **kw: seen.update(kw, url=url) or b"x")
    assert net.fetch("https://example.org/a", _cfg(), headers={"Range": "bytes=0-1"}) == b"x"
    assert seen["rate"] == 2.0 and seen["retries"] == 4 and seen["backoff_base"] == 0.5
    assert seen["timeout"] == 7 and seen["total_limit"] == 9 and seen["max_redirects"] == 3
    assert seen["allowed_hosts"] == ["example.org"] and seen["cache"] is None
    assert seen["headers"] == {"User-Agent": "UA-test", "Range": "bytes=0-1"}
    assert (seen["slowdown"], seen["recovery"], seen["max_gap"]) == (2.0, 0.5, 10.0)


def test_download_file_writes_once(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(net, "fetch", lambda url, cfg, **kw: calls.append(url) or b"body")
    dest = tmp_path / "sub" / "file.bin"
    assert net.download_file("https://example.org/f", dest, _cfg()) == dest
    assert dest.read_bytes() == b"body"
    net.download_file("https://example.org/f", dest, _cfg())
    assert calls == ["https://example.org/f"]


def test_dropped_connection_mid_body_is_retried(server, tmp_path):
    base, hits = server
    assert _get(f"{base}/truncated", tmp_path) == b"complete"
    assert hits["/truncated"] == 2


def test_throttling_slows_the_host_then_recovers(server, tmp_path):
    base, _ = server
    host, rate = "127.0.0.1", 1000.0
    net._host_gap.pop(host, None)
    kw = dict(rate=rate, slowdown=4.0, recovery=0.5, max_gap=0.05)
    with pytest.raises(net.FetchError):
        _get(f"{base}/always503", tmp_path, retries=2, **kw)
    assert net.host_gap(host, rate) == pytest.approx(0.05)  # 3 x 503, capped at max_gap
    _get(f"{base}/ok", tmp_path, **kw)
    assert net.host_gap(host, rate) == pytest.approx(0.025)  # one success halves it
    for _ in range(10):
        _get(f"{base}/ok", None, **kw)
    assert net.host_gap(host, rate) == pytest.approx(1 / rate)  # never below 1 / rate
    net._host_gap.pop(host, None)


def test_non_throttle_errors_do_not_slow_down(server, tmp_path):
    base, _ = server
    net._host_gap.pop("127.0.0.1", None)
    _get(f"{base}/truncated", tmp_path, slowdown=4.0, recovery=1.0, max_gap=1.0)
    assert net.host_gap("127.0.0.1", 1000.0) == pytest.approx(1 / 1000.0)
