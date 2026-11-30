from urllib.parse import urlsplit

import duckdb
import pandas as pd
import pytest

from src import warehouse
from src.url_parser import canonicalize
from tests.synth import benign_frame, phish_urls, small_cfg

CRAWLS = [("CC-A", "2024-10-09"), ("CC-B", "2024-11-12")]


def _phish(n=30):
    urls = pd.Series(phish_urls(n, seed=0)).map(canonicalize)
    seen = pd.Timestamp("2024-10-15", tz="UTC") + pd.to_timedelta(range(n), unit="D")
    return pd.DataFrame(
        {
            "url": urls,
            "first_seen": seen,
            "last_seen": seen,
            "n_snapshots": 1,
            "campaign": range(n),
            "week_key": [int(f"{t.isocalendar().year}{t.isocalendar().week:02d}") for t in seen],
            "weeks_spanned": 1,
            "source_name": "OpenPhish",
        }
    )


def clash_host() -> str:
    """Host of the first synthetic phishing URL (a benign row on it must be dropped)."""
    return urlsplit(_phish()["url"].iloc[0]).hostname


@pytest.fixture
def con(tmp_path):
    cfg = small_cfg(tmp_path)
    benign = benign_frame(20, 3, CRAWLS, seed=0)
    # the same URL in both crawls must keep only the earlier crawl
    dup = (
        benign[benign["crawl_id"] == "CC-A"]
        .head(1)
        .assign(crawl_id="CC-B", crawl_midpoint=pd.Timestamp("2024-11-12", tz="UTC"))
    )
    # a benign domain that also hosts phishing must be dropped
    phish = _phish()
    clash = benign.head(1).assign(url=f"http://{clash_host()}/home", domain=clash_host())
    benign = pd.concat([benign, dup, clash], ignore_index=True).assign(source_name="CommonCrawl")
    benign["url"] = benign["url"].map(canonicalize)
    c = duckdb.connect()
    warehouse.create_schema(c)
    warehouse.load_star_schema(c, phish, benign, cfg)
    return c


def test_every_table_exists(con):
    names = set(con.execute("SELECT table_name FROM information_schema.tables").df()["table_name"])
    assert {
        "dim_source",
        "dim_week",
        "dim_domain",
        "dim_url",
        "dim_campaign",
        "fact_url_observation",
        "canary_labels",
    } <= names


@pytest.mark.parametrize(
    ("col", "dim"),
    [
        ("url_key", "dim_url"),
        ("domain_key", "dim_domain"),
        ("source_key", "dim_source"),
        ("campaign_key", "dim_campaign"),
        ("week_key", "dim_week"),
    ],
)
def test_foreign_keys_resolve(con, col, dim):
    orphans = con.execute(
        f"SELECT count(*) FROM fact_url_observation f WHERE f.{col} IS NOT NULL "
        f"AND f.{col} NOT IN (SELECT {col} FROM {dim})"
    ).fetchone()[0]
    assert orphans == 0


def test_benign_rules(con):
    f = con.execute("SELECT * FROM fact_url_observation f JOIN dim_url USING (url_key)").df()
    benign = f[f["label"] == 0]
    assert benign["url_key"].is_unique  # earliest crawl only
    assert not benign["url_canonical"].str.contains(clash_host(), regex=False).any()
    assert benign["week_key"].isna().all() and benign["campaign_key"].isna().all()
    assert f.loc[f["label"] == 1, "crawl_id"].isna().all()


def test_week_blend_brackets_crawls(con):
    w = con.execute("SELECT * FROM dim_week ORDER BY study_week").df()
    assert len(w) == 107 and w["study_week"].tolist()[:2] == [1, 2]
    mid = w[w["week_key"] == 202444].iloc[0]  # between the two crawl midpoints
    assert (mid["crawl_a"], mid["crawl_b"]) == ("CC-A", "CC-B") and 0 < mid["blend_weight_a"] < 1
    late = w.iloc[-1]
    assert late["crawl_a"] == late["crawl_b"] == "CC-B" and late["blend_weight_a"] == 1


def test_scope_drops_root_only_urls_of_both_classes(tmp_path):
    cfg = small_cfg(tmp_path)
    phish = _phish(4)
    phish.loc[0, "url"] = "http://root-only.xyz/"
    benign = benign_frame(5, 2, CRAWLS, seed=0).assign(source_name="CommonCrawl")
    benign["url"] = benign["url"].map(canonicalize)
    benign.loc[0, "url"] = "https://site0.com/"
    benign.loc[1, "url"] = "https://site0.com/?q=1"  # a query keeps it in scope
    c = duckdb.connect()
    warehouse.create_schema(c)
    warehouse.load_star_schema(c, phish, benign, cfg)
    urls = set(c.execute("SELECT url_canonical FROM dim_url").df()["url_canonical"])
    assert "http://root-only.xyz/" not in urls and "https://site0.com/" not in urls
    assert "https://site0.com/?q=1" in urls
    cfg["scope"]["path_bearing_only"] = False
    c2 = duckdb.connect()
    warehouse.create_schema(c2)
    warehouse.load_star_schema(c2, phish, benign, cfg)
    assert "http://root-only.xyz/" in set(
        c2.execute("SELECT url_canonical FROM dim_url").df()["url_canonical"]
    )


def test_family_ids_survive_a_rebuild(tmp_path):
    cfg = small_cfg(tmp_path)
    phish = _phish(6).assign(campaign=[0, 0, 0, 1, 1, 2], family_id=[4, 4, 9, 7, None, None])
    benign = benign_frame(5, 2, CRAWLS, seed=0).assign(source_name="CommonCrawl")
    benign["url"] = benign["url"].map(canonicalize)
    c = duckdb.connect()
    warehouse.create_schema(c)
    warehouse.load_star_schema(c, phish, benign, cfg)
    fam = c.execute(
        "SELECT n_urls, family_id FROM dim_campaign ORDER BY n_urls DESC, family_id"
    ).df()
    assert fam["family_id"].tolist()[:2] == [
        4,
        7,
    ]  # majority family; a campaign without ids stays NULL
    assert fam["family_id"].isna().sum() == 1
