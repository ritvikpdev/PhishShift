"""URL handling: canonical form, components, domain identity, and defanging for display.

Parsing is per URL (urllib), applied with Series.map; it is cheap next to model fitting.
"""

import re
from urllib.parse import urlsplit

import tldextract

# Offline public-suffix list (the snapshot bundled with tldextract): never fetched from the network.
_EXTRACT = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
_PCT = re.compile(r"%([0-9A-Fa-f]{2})")
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_DEFAULT_PORT = {"http": 80, "https": 443}


def _decode_unreserved(text: str) -> str:
    """Percent-decode unreserved characters only (RFC 3986); other escapes are kept, uppercased."""

    def repl(m: re.Match) -> str:
        ch = chr(int(m.group(1), 16))
        return ch if ch in _UNRESERVED else "%" + m.group(1).upper()

    return _PCT.sub(repl, text)


def canonicalize(url: str) -> str | None:
    """Canonical URL, or None if unparsable or hostless.

    Strip; lowercase scheme and host; drop `www.`; drop default ports; percent-decode unreserved
    characters; an empty path becomes `/`. User info is kept: `@` tricks are a phishing signal.
    """
    if not isinstance(url, str) or not (s := url.strip()):
        return None
    try:
        parts = urlsplit(s)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if not parts.scheme or not host:
        return None
    scheme = parts.scheme.lower()
    host = host.rstrip(".").removeprefix("www.")
    if not host:
        return None
    netloc = f"[{host}]" if ":" in host else host
    if port is not None and _DEFAULT_PORT.get(scheme) != port:
        netloc += f":{port}"
    if "@" in parts.netloc:
        netloc = parts.netloc.rsplit("@", 1)[0] + "@" + netloc
    out = f"{scheme}://{netloc}{_decode_unreserved(parts.path) or '/'}"
    if parts.query:
        out += "?" + _decode_unreserved(parts.query)
    if parts.fragment:
        out += "#" + _decode_unreserved(parts.fragment)
    return out


def componentize(url: str) -> dict:
    """Parts of a (canonical) URL: scheme, userinfo, host, subdomain, registered_domain, tld, port,
    path, query, fragment, url_length."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    ext = _EXTRACT(host)
    registered = ext.top_domain_under_public_suffix
    userinfo = parts.netloc.rsplit("@", 1)[0] if "@" in parts.netloc else ""
    try:
        port = parts.port
    except ValueError:
        port = None
    return {
        "scheme": parts.scheme,
        "userinfo": userinfo,
        "host": host,
        "subdomain": ext.subdomain,
        "registered_domain": registered or host,
        "tld": ext.suffix,
        "port": port,
        "path": parts.path,
        "query": parts.query,
        "fragment": parts.fragment,
        "url_length": len(url),
    }


def domain_identity(components: dict, shared_hosts: list[str]) -> tuple[str, bool]:
    """(identity, is_shared): registered domain, or the full host on shared-hosting platforms."""
    host = components["host"]
    for shared in shared_hosts:
        if host == shared or host.endswith("." + shared):
            return host, True
    return components["registered_domain"], False


def defang(url: str) -> str:
    """Display-safe URL: `hxxp(s)://` and `[.]` in the host part. Use for every URL shown."""
    scheme, sep, rest = str(url).partition("://")
    if not sep:
        scheme, rest = "", str(url)
    netloc, slash, tail = rest.partition("/")
    safe_scheme = scheme.lower().replace("http", "hxxp") + "[://]" if sep else ""
    return safe_scheme + netloc.replace(".", "[.]") + slash + tail
