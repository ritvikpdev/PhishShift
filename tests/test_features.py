import pandas as pd
import pytest
from scipy import sparse

from src import features
from src.config import load_config
from tests.synth import phish_urls

FORBIDDEN = {
    "source",
    "source_name",
    "source_key",
    "crawl_id",
    "feed",
    "tranco_rank_bucket",
    "bucket",
    "benign_group",
    "label",
}


def _df():
    urls = phish_urls(20, seed=0) + [f"https://www.site{i}.com/blog/post-{i}" for i in range(20)]
    return pd.DataFrame(
        {"url": urls, "source_name": "x", "crawl_id": "y", "label": [1] * 20 + [0] * 20}
    )


def test_engineered_uses_url_only():
    df = _df()
    out = features.engineered(df, features.fit_bins(df), keywords=["login", "verify"])
    assert list(out.columns) == features.ENGINEERED
    assert not FORBIDDEN & set(out.columns)
    same = features.engineered(
        df.drop(columns=["source_name", "crawl_id", "label"]),
        features.fit_bins(df),
        ["login", "verify"],
    )
    pd.testing.assert_frame_equal(out, same)
    assert out.notna().all().all()


def test_engineered_values():
    df = pd.DataFrame({"url": ["https://a.b.example.com:8080/x/y?p=1&q=2", "http://10.0.0.1/"]})
    out = features.engineered(df, {"len_tertiles": [0, 0], "tld_freq": {"com": 0.5}})
    assert out.loc[
        0, ["n_subdomains", "path_depth", "n_params", "has_port", "is_https", "tld_freq"]
    ].tolist() == [2, 2, 2, 1, 1, 0.5]
    assert out.loc[1, "is_ip"] == 1


def test_vectorizer_is_sparse_and_hashing_counts_unseen_ngrams():
    cfg = load_config()["features"] | {
        "char_min_df": 1,
        "token_min_df": 1,
        "char_max_features": 1000,
    }
    df = _df()
    x = features.UrlVectorizer(cfg).fit(df["url"]).transform(df["url"])
    assert sparse.issparse(x) and x.shape[0] == 40
    h = features.HashedNgrams(2**12, (4, 4), use_idf=False).fit(df["url"])
    unseen = h.transform(pd.Series(["zzzzqqqq"]))
    assert unseen.sum() == pytest.approx(len("zzzzqqqq") - 3)


def test_transactions_items():
    df = pd.DataFrame({"url": ["http://login.evil.xyz/verify/acct?id=1", "https://www.site.com/"]})
    bins = {"len_tertiles": [25, 30], "tld_freq": {}}
    vocab = {"host": {"login"}, "path": {"verify"}}
    tx = features.transactions(df, bins, vocab)
    assert {
        "TLD=xyz",
        "HAS_QUERY",
        "HOST_TOK=login",
        "PATH_TOK=verify",
        "LEN=long",
        "SUBDOMAINS=1",
    } <= tx[0]
    assert "HAS_QUERY" not in tx[1] and "LEN=short" in tx[1]
