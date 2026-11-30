import pytest

from src.url_parser import canonicalize, componentize, defang, domain_identity


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("  HTTP://WWW.Example.COM:80 ", "http://example.com/"),
        ("https://a.com:443/x", "https://a.com/x"),
        ("https://a.com:8443/x", "https://a.com:8443/x"),
        ("http://a.com/%7Euser/%2f?q=%41&r=%20", "http://a.com/~user/%2F?q=A&r=%20"),
        ("http://paypal.com@evil.xyz/login", "http://paypal.com@evil.xyz/login"),
        ("http://a.com/p#Frag", "http://a.com/p#Frag"),
        ("http://[::1]:8080/", "http://[::1]:8080/"),
    ],
)
def test_canonicalize(raw, canonical):
    assert canonicalize(raw) == canonical


@pytest.mark.parametrize(
    "bad", ["", "   ", "no scheme.com/x", "http:///nohost", "http://a.com:99999/", None]
)
def test_canonicalize_rejects(bad):
    assert canonicalize(bad) is None


def test_componentize_uses_public_suffix_offline():
    c = componentize("http://login.secure.paypal.co.uk/a?b=1")
    assert (c["registered_domain"], c["tld"], c["subdomain"]) == (
        "paypal.co.uk",
        "co.uk",
        "login.secure",
    )
    assert (c["path"], c["query"]) == ("/a", "b=1")
    assert componentize("http://10.0.0.1/x")["registered_domain"] == "10.0.0.1"


def test_domain_identity_keys_shared_hosts_by_full_host():
    shared = ["github.io", "sites.google.com"]
    assert domain_identity(componentize("https://alice.github.io/x"), shared) == (
        "alice.github.io",
        True,
    )
    assert domain_identity(componentize("https://sites.google.com/view/x"), shared) == (
        "sites.google.com",
        True,
    )
    assert domain_identity(componentize("https://mail.example.org/"), shared) == (
        "example.org",
        False,
    )


def test_defang():
    assert defang("https://login.evil.xyz/a.b?c=d") == "hxxps[://]login[.]evil[.]xyz/a.b?c=d"
    assert defang("evil.xyz/x") == "evil[.]xyz/x"
    assert "." not in defang("http://a.b.c/").split("/")[0].replace("[.]", "")
