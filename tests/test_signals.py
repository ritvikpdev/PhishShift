import numpy as np
import pandas as pd
import pytest

from src import models, radar, streams
from tests.synth import phish_urls, small_cfg
from tests.test_models import _training


@pytest.fixture
def ref_and_streams(tmp_path):
    cfg = small_cfg(tmp_path)
    m = models.train(_training(), "logreg", cfg, seed=0)
    benign = [f"https://www.site{i % 50}.com/news/article-{i}" for i in range(300)]
    anchor = pd.DataFrame({"url_key": range(300), "url": benign, "week_key": 1})
    ref = radar.Reference.fit(anchor, m, None, cfg)
    shifted = pd.DataFrame({"url_key": range(300), "url": phish_urls(300, seed=9), "week_key": 2})
    return ref, anchor, shifted


def test_s1_is_bounded_zero_on_same_and_grows_with_shift(ref_and_streams):
    ref, anchor, shifted = ref_and_streams
    same = radar.signals(ref, anchor, "whole", "anchor")
    moved = radar.signals(ref, shifted, "whole", "anchor")
    assert same["s1"] == pytest.approx(0.0, abs=1e-12)
    assert 0 < moved["s1"] <= 1
    assert 0 <= moved["b1"] <= 1


def test_signals_never_read_labels(ref_and_streams):
    ref, anchor, _ = ref_and_streams
    a = radar.signals(ref, anchor.assign(label=1, campaign_key=1), "whole", "anchor")
    b = radar.signals(ref, anchor.assign(label=0, campaign_key=-7), "whole", "anchor")
    assert a == b == radar.signals(ref, anchor, "whole", "anchor")


def test_reference_rejects_labeled_anchor(ref_and_streams):
    ref, anchor, _ = ref_and_streams
    with pytest.raises(ValueError, match="unlabeled"):
        radar.Reference.fit(anchor.assign(label=0), ref.model, None, ref.cfg)
    assert "label" not in streams.drop_labels(anchor.assign(label=0)).columns


def test_unbuilt_slices_raise(ref_and_streams):
    ref, anchor, _ = ref_and_streams
    with pytest.raises(NotImplementedError):
        radar.signals(ref, anchor, "risky", "anchor")
    assert np.isfinite(ref.score_mean)
