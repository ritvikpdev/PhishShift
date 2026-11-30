import duckdb
import numpy as np
import pandas as pd
import pytest

from src import streams, warehouse
from src.url_parser import canonicalize
from tests.synth import benign_frame, small_cfg
from tests.test_warehouse import CRAWLS, _phish


@pytest.fixture
def setup(tmp_path):
    cfg = small_cfg(tmp_path)
    cfg["modes"]["realistic"]["phish_per_week"] = 3
    cfg["modes"]["realistic"]["benign_ratio"] = 10
    b = benign_frame(40, 5, CRAWLS, seed=1).assign(source_name="CommonCrawl")
    b["url"] = b["url"].map(canonicalize)
    con = duckdb.connect()
    warehouse.create_schema(con)
    warehouse.load_star_schema(con, _phish(60), b, cfg)
    return con, cfg


def test_ratio_views_and_shared_phishing(setup):
    con, cfg = setup
    mon = streams.build_stream(con, 202444, "realistic", cfg, seed=0, view="monitored")
    trn = streams.build_stream(con, 202444, "realistic", cfg, seed=0, view="training")
    assert (mon["label"] == 1).sum() == 3 and (mon["label"] == 0).sum() == 30
    assert set(mon.loc[mon.label == 1, "url_key"]) == set(trn.loc[trn.label == 1, "url_key"])
    groups = (
        con.execute("SELECT domain_key, benign_group FROM dim_domain")
        .df()
        .set_index("domain_key")["benign_group"]
    )
    assert set(groups[mon.loc[mon.label == 0, "domain_key"]]) == {"eval"}
    assert set(groups[trn.loc[trn.label == 0, "domain_key"]]) == {"train"}
    assert mon.loc[mon.label == 0, "url_key"].is_unique  # no replacement within a week


def test_seeded(setup):
    con, cfg = setup
    a = streams.build_stream(con, 202444, "realistic", cfg, seed=5)
    b = streams.build_stream(con, 202444, "realistic", cfg, seed=5)
    c = streams.build_stream(con, 202444, "realistic", cfg, seed=6)
    assert a.equals(b) and not a.equals(c)


def test_bad_view_raises(setup):
    con, cfg = setup
    with pytest.raises(ValueError):
        streams.build_stream(con, 202444, "realistic", cfg, seed=0, view="test")


def test_drop_labels_keeps_only_unlabeled_columns():
    df = pd.DataFrame(
        {
            "url_key": [1],
            "url": ["u"],
            "week_key": [1],
            "label": [1],
            "campaign_key": [9],
            "crawl_id": [None],
            "domain_key": [3],
        }
    )
    assert list(streams.drop_labels(df).columns) == ["url_key", "url", "week_key"]


def test_slices_and_reuse():
    df = pd.DataFrame({"url_key": [1, 2, 2, 3], "label": [0, 0, 0, 1]})
    hi, lo = streams.risky_slice(df, np.array([0.9, 0.1, 0.5, 0.95]), 0.5)
    assert hi.index.tolist() == [0, 3] and lo.index.tolist() == [1, 2]
    assert streams.reuse_factor(df) == 1.5
