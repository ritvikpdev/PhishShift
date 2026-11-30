import copy

import numpy as np
import pandas as pd
import pytest

from src import models, radar, streams
from tests.synth import phish_urls, small_cfg
from tests.test_models import _training


def _same(a: dict, b: dict) -> bool:
    return pd.Series(a).equals(pd.Series(b))  # NaN-aware


@pytest.fixture
def setup(tmp_path):
    cfg = small_cfg(tmp_path)
    cfg["signals"]["ref_centroids_k"] = 5
    train = _training()
    m = models.train(train, "logreg", cfg, seed=0)
    rules = radar.fit_rules(train, cfg)
    benign = [f"https://www.site{i % 50}.com/news/article-{i}" for i in range(400)]
    anchor = pd.DataFrame({"url_key": range(400), "url": benign, "week_key": 1})
    ref = radar.Reference.fit(anchor, m, rules, cfg)
    shifted = pd.DataFrame(
        {"url_key": range(1000, 1300), "url": phish_urls(300, seed=9), "week_key": 2}
    )
    return ref, anchor, shifted, cfg


def test_s1_bounded_zero_on_anchor_and_grows_with_shift(setup):
    ref, anchor, shifted, _ = setup
    same = radar.signals(ref, anchor, "whole", "anchor")
    moved = radar.signals(ref, shifted, "whole", "anchor")
    assert same["s1"] == pytest.approx(0.0, abs=1e-12)
    assert 0 < moved["s1"] <= 1 and moved["s3"] > same["s3"]
    assert 0 <= moved["b1"] <= 1 and moved["b2"] > same["b2"] and moved["b3"] > same["b3"]


def test_signals_never_read_labels(setup):
    ref, anchor, _, _ = setup
    a = radar.signals(ref, anchor.assign(label=1, campaign_key=1, crawl_id="x"), "risky", "anchor")
    b = radar.signals(
        ref, anchor.assign(label=0, campaign_key=-7, crawl_id=None), "risky", "anchor"
    )
    assert _same(a, b) and _same(a, radar.signals(ref, anchor, "risky", "anchor"))


def test_reference_rejects_labeled_anchor(setup):
    ref, anchor, _, cfg = setup
    with pytest.raises(ValueError, match="unlabeled"):
        radar.Reference.fit(anchor.assign(label=0), ref.model, ref.rules, cfg)
    assert "label" not in streams.drop_labels(anchor.assign(label=0)).columns


def test_slice_shares_on_the_anchor_match_their_quantiles(setup):
    ref, anchor, _, cfg = setup
    q = cfg["signals"]
    assert radar.signals(ref, anchor, "risky", "anchor")["s4"] == pytest.approx(
        q["risky_top_q"], abs=0.02
    )
    assert radar.signals(ref, anchor, "novel", "anchor")["s4"] == pytest.approx(
        q["novel_top_q"], abs=0.02
    )
    assert np.isnan(radar.signals(ref, anchor, "whole", "anchor")["s4"])


def test_novelty_higher_for_unseen_url_styles(setup):
    ref, anchor, shifted, _ = setup
    assert radar.novelty(ref, shifted).mean() > radar.novelty(ref, anchor).mean() + 0.1


def test_orphan_share_in_unit_interval(setup):
    ref, anchor, shifted, _ = setup
    for df in (anchor, shifted):
        assert 0 <= radar.signals(ref, df, "whole", "anchor")["s2"] <= 1


def test_recent_reference_uses_previous_weeks(setup):
    ref, anchor, shifted, _ = setup
    steady = pd.concat([anchor.assign(week_key=w) for w in range(1, 7)], ignore_index=True)
    out = radar.signals(ref, steady, "whole", "recent")
    assert out["s1"] == pytest.approx(0.0, abs=1e-12)
    jump = pd.concat([steady[steady.week_key < 6], shifted.assign(week_key=6)], ignore_index=True)
    assert radar.signals(ref, jump, "whole", "recent")["s1"] > 0.1


def test_reference_fitted_on_anchor_only_and_never_updated(setup):
    ref, anchor, shifted, _ = setup
    before = copy.deepcopy(ref.cutoffs)
    scores = models.score(ref.model, anchor)
    assert ref.cutoffs["risky"] == pytest.approx(
        np.quantile(scores, 1 - ref.cfg["signals"]["risky_top_q"])
    )
    for df in (shifted, anchor):
        radar.signals(ref, df, "novel", "anchor")
    assert ref.cutoffs == before and len(ref.anchor_rows) == len(anchor)


def test_unknown_slice_raises(setup):
    ref, anchor, _, _ = setup
    with pytest.raises(ValueError):
        radar.signals(ref, anchor, "middle", "anchor")


def test_run_signals_table_shape_and_recent_reaches_into_anchor(setup):
    from scipy import sparse

    ref, anchor, shifted, _ = setup
    later = pd.concat(
        [anchor.assign(week_key=w) for w in (2, 3)] + [shifted.assign(week_key=4)],
        ignore_index=True,
    )
    rows, grams = radar.row_cache(ref, later)
    all_rows = pd.concat([ref.anchor_rows, rows], ignore_index=True)
    all_grams = sparse.vstack([ref.anchor_ngrams, grams], format="csr")
    urls = pd.concat([anchor["url"], later["url"]], ignore_index=True)
    t = radar.run_signals(ref, all_rows, all_grams, urls, [2, 3, 4])
    assert len(t) == 3 * len(radar.SLICES) * len(radar.REFERENCES)
    whole = t[(t["slice"] == "whole")].set_index(["week_key", "reference"])["s1"]
    assert whole[(2, "recent")] == pytest.approx(0.0, abs=1e-12)  # recent = the anchor week
    assert whole[(4, "anchor")] > 0.1 and whole[(4, "recent")] > 0.1


def test_url_cache_matches_direct_rows(setup):
    ref, anchor, shifted, _ = setup
    stream = pd.concat(
        [anchor.head(50).assign(week_key=3), shifted.head(20).assign(week_key=3)], ignore_index=True
    )
    cache = radar.UrlCache.build(ref, pd.concat([anchor, shifted]))
    rows, grams, x = cache.take(stream)
    direct, dgrams = radar.row_cache(ref, stream)
    pd.testing.assert_frame_equal(
        rows[direct.columns].reset_index(drop=True), direct, check_dtype=False
    )
    assert (grams != dgrams).nnz == 0 and x.shape[0] == len(stream)
