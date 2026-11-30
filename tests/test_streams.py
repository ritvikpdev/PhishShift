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


def test_cycle_draws_no_repeats_until_exhausted_then_even():
    rng = np.random.default_rng(0)
    draws = streams.cycle_draws(10, [4, 4, 4, 4, 4], rng)
    assert all(len(set(d)) == len(d) for d in draws)  # no repeat inside a draw
    first = np.concatenate(draws[:2])
    assert len(set(first)) == 8  # no reuse before the pool is exhausted
    uses = np.bincount(np.concatenate(draws), minlength=10)
    assert uses.max() - uses.min() <= 1 and uses.sum() == 20
    assert [len(d) for d in streams.cycle_draws(3, [5], rng)] == [3]  # capped at the pool


@pytest.fixture
def big(tmp_path):
    cfg = small_cfg(tmp_path)
    cfg["modes"]["realistic"].update(
        phish_per_week=3, benign_ratio=10, chronological_phish_per_week=2
    )
    cfg["layout"] = {"train_weeks": 2, "ref_weeks": 2, "monitor_weeks": 3}
    b = benign_frame(40, 10, CRAWLS, seed=1).assign(source_name="CommonCrawl")
    b["url"] = b["url"].map(canonicalize)
    con = duckdb.connect()
    warehouse.create_schema(con)
    warehouse.load_star_schema(con, _phish(60), b, cfg)
    return con, cfg


def test_chronological_run_counts_and_benign_cycling(big):
    con, cfg = big
    weeks = [202443, 202444, 202445, 202446]
    run = streams.build_chronological_run(
        con, "realistic", cfg, 0, weeks, "monitored", phish_per_week=2
    )
    per = run.groupby(["week_key", "label"]).size().unstack()
    assert (per[1] == 2).all() and (per[0] == 20).all()
    benign = run[run["label"] == 0]
    assert benign.groupby("week_key")["url_key"].apply(lambda s: s.is_unique).all()
    assert streams.reuse_factor(run) == 1.0  # 80 draws from a pool larger than 80: no reuse
    again = streams.build_chronological_run(
        con, "realistic", cfg, 0, weeks, "monitored", phish_per_week=2
    )
    pd.testing.assert_frame_equal(run, again)


def test_stationary_run_layout_leakage_and_seeds(big):
    con, cfg = big
    a = streams.build_stationary_run(con, "realistic", cfg, base_seed=1, seed=10)
    b = streams.build_stationary_run(con, "realistic", cfg, base_seed=1, seed=11)
    mon, trn = a["monitored"], a["training"]
    assert sorted(mon["synthetic_week"].unique()) == list(range(1, 8))
    assert set(trn["synthetic_week"]) <= {1, 2}
    later = mon[mon["synthetic_week"] > 2]
    assert not set(trn["campaign_key"].dropna()) & set(later.loc[later.label == 1, "campaign_key"])
    groups = (
        con.execute("SELECT domain_key, benign_group FROM dim_domain")
        .df()
        .set_index("domain_key")["benign_group"]
    )
    assert set(groups[trn.loc[trn.label == 0, "domain_key"]]) == {"train"}
    assert set(groups[mon.loc[mon.label == 0, "domain_key"]]) == {"eval"}
    # the base seed fixes the training data and the anchor weeks; the seed changes the rest
    pd.testing.assert_frame_equal(trn, b["training"])
    anchor = lambda r: r["monitored"][r["monitored"]["synthetic_week"] <= 2].reset_index(drop=True)  # noqa: E731
    pd.testing.assert_frame_equal(anchor(a), anchor(b))
    assert not later.reset_index(drop=True).equals(
        b["monitored"][b["monitored"]["synthetic_week"] > 2].reset_index(drop=True)
    )
