import numpy as np
import pandas as pd

from src import canary
from src.config import load_config


class _Ref:
    def __init__(self, anchor_scores, novel_cut, threshold, cfg):
        self.cfg = cfg
        self.anchor_rows = pd.DataFrame({"score": anchor_scores})
        self.cutoffs = {"novel": novel_cut}
        self.model = type("M", (), {"threshold": threshold})()


def test_sample_canary_halves_and_blind_spot():
    cfg = load_config()
    rng = np.random.default_rng(0)
    n = 5000
    df = pd.DataFrame({"label": (rng.random(n) < 0.05).astype(int)})
    scores = rng.random(n)
    novelty = rng.random(n)
    ref = _Ref(rng.random(2000), novel_cut=0.9, threshold=0.8, cfg=cfg)
    s = canary.sample_canary(df, scores, novelty, ref, 100, 0.5, 3, seed=1)
    assert (s["canary_kind"] == "stratified").sum() == 50 and (
        s["canary_kind"] == "blind_spot"
    ).sum() == 50
    blind = s[s["canary_kind"] == "blind_spot"]
    assert (novelty[blind["row"]] > 0.9).all() and (scores[blind["row"]] <= 0.8).all()
    strat = s[s["canary_kind"] == "stratified"]
    assert (
        strat["score_band"].value_counts().loc[9] > strat["score_band"].value_counts().drop(9).max()
    )
    assert 0 <= canary.blind_spot_rate(s) <= 1


def test_stratified_estimate_is_unbiased_and_covers_with_enough_labels():
    c = load_config()["canary"] | {"n_boot": 200}
    r = canary.coverage_check(20_000, 0.2, 500, c, runs=100, seed=0)
    assert abs(r["mean_estimate"] - r["truth"]) < 0.01 and r["coverage"] >= 0.85


def test_canary_labels_returns_the_sampled_rows_per_week():
    cfg = load_config()
    rng = np.random.default_rng(0)
    n = 3000
    df = pd.DataFrame(
        {
            "label": (rng.random(n) < 0.05).astype(int),
            "t": np.repeat([5, 6, 7], n // 3),
            "url_key": np.arange(n),
        }
    )
    scores, novelty = rng.random(n), rng.random(n)
    ref = _Ref(rng.random(2000), novel_cut=0.9, threshold=0.8, cfg=cfg)
    rows = canary.canary_labels(df, scores, novelty, ref, cfg["canary"], 3, "t")
    sizes = rows.groupby("t").size()
    assert list(sizes.index) == [5, 6, 7] and sizes.between(90, 100).all()
    assert rows["url_key"].is_unique
    # the same sample as sample_canary with the per-week seed
    wk = df[df["t"] == 6].reset_index(drop=True)
    m = (df["t"] == 6).to_numpy()
    s = canary.sample_canary(wk, scores[m], novelty[m], ref, 100, 0.5, 3, seed=3 * 1000 + 6)
    assert set(rows.loc[rows["t"] == 6, "url_key"]) == set(wk.loc[s["row"], "url_key"])
