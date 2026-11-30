import pandas as pd

from src import static_sets


def test_label_check_uses_known_phishing_domains_not_popularity():
    # phishing (label 7) hosted on a popular platform must not look legitimate
    df = pd.DataFrame(
        {
            "url": [
                "http://evil-a.xyz/x",
                "http://evil-b.top/y",
                "http://x.web.app/login",
                "http://news.example.com/a",
                "http://shop.example.org/b",
                "http://blog.sample.net/c",
            ],
            "label_raw": [7, 7, 7, 3, 3, 3],
        }
    )
    tranco = pd.DataFrame({"rank": [1, 2, 3], "domain": ["web.app", "example.com", "example.org"]})
    check = static_sets.label_check(
        df, tranco, top=3, known_phish={"evil-a.xyz", "evil-b.top"}, platforms={"web.app"}
    )
    assert static_sets.phishing_value(check) == 7
    row = check.set_index("label_raw")
    assert row.loc[7, "known_phish_share"] == 2 / 3 and row.loc[3, "known_phish_share"] == 0
    assert row.loc[7, "top_share"] == 1 / 3  # popularity alone would have pointed the wrong way


def test_normalise_maps_labels_and_drops_conflicts():
    raw = pd.DataFrame(
        {
            "url": [
                "http://A.com/x",
                "http://a.com/x",
                "http://b.com/",
                "http://c.com/",
                "http://c.com/",
            ],
            "label_raw": [0, 0, 1, 0, 1],
            "had_scheme": True,
        }
    )
    out = static_sets.normalise(raw, phish_value=0)
    assert out.set_index("url")["label"].to_dict() == {"http://a.com/x": 1, "http://b.com/": 0}


def test_load_adds_scheme(tmp_path):
    cfg = {"paths": {"raw": str(tmp_path)}}
    (tmp_path / "huggingface").mkdir()
    pd.DataFrame({"url": ["site.com/a", "https://x.org/"], "label": [0, 1]}).to_csv(
        tmp_path / "huggingface" / "PhishBenignDataset.csv", index=False
    )
    df = static_sets.load_static_set("huggingface", cfg)
    assert df["url"].tolist() == ["http://site.com/a", "https://x.org/"]
    assert df["had_scheme"].tolist() == [False, True]
