import pandas as pd

from src import audit
from src.config import load_config


def test_form_features():
    df = pd.DataFrame(
        {"url": ["https://a.com/", "http://b.com/x/", "https://c.com/p?q=1", "http://d.com/p"]}
    )
    f = audit.form_features(df)
    assert f["root_path"].tolist() == [1, 0, 0, 0]
    assert f["https"].tolist() == [1, 0, 1, 0]
    assert f["trailing_slash"].tolist() == [1, 1, 0, 0]
    assert f["has_query"].tolist() == [0, 0, 1, 0]


def test_audit_flags_a_pure_form_shortcut_and_not_balanced_form():
    cfg = load_config()
    shortcut = pd.DataFrame(
        {"url": ["http://x.com/"] * 50 + ["https://y.com/a?b=1"] * 50, "label": [1] * 50 + [0] * 50}
    )
    assert audit.shortcut_audit(shortcut, shortcut, cfg) > 0.99
    forms = ["http://x.com/", "https://y.com/a?b=1"] * 50
    balanced = pd.DataFrame({"url": forms, "label": [1, 1, 0, 0] * 25})
    assert abs(audit.shortcut_audit(balanced, balanced, cfg) - 0.5) < 0.05


def test_has_subdomain_uses_registered_domain():
    df = pd.DataFrame(
        {"url": ["https://example.co.uk/a", "https://login.example.co.uk/a", "http://10.0.0.1/x"]}
    )
    assert audit.form_features(df)["has_subdomain"].tolist() == [0, 1, 0]
