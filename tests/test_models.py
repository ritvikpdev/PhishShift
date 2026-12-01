import numpy as np
import pandas as pd
import pytest

from src import models
from tests.synth import phish_urls, small_cfg


def _training(n_p=80, n_b=400):
    urls = phish_urls(n_p, seed=0) + [
        f"https://www.site{i % 90}.com/news/article-{i}" for i in range(n_b)
    ]
    label = np.r_[np.ones(n_p), np.zeros(n_b)].astype(int)
    return pd.DataFrame(
        {
            "url": urls,
            "label": label,
            "url_key": np.arange(n_p + n_b),
            "campaign_key": np.where(label == 1, np.arange(n_p + n_b) // 2, -1),
            "domain_key": np.where(label == 0, np.arange(n_p + n_b) % 90, -1),
        }
    )


def test_train_separates_and_tracks_footprint(tmp_path):
    cfg = small_cfg(tmp_path)
    df = _training()
    m = models.train(df, "logreg", cfg, seed=0)
    s = models.score(m, df)
    assert s[df.label == 1].mean() > s[df.label == 0].mean() + 0.3
    assert m.r_val > 0.8 and m.train_url_keys == set(df["url_key"])
    p = models.calibrated(m, df, "realistic")
    assert ((p >= 0) & (p <= 1)).all()
    assert p.mean() < models.calibrated(m, df, "dev").mean()  # 1:100 prior is lower than 1:5


def test_exclude_seen_drops_urls_and_benign_training_domains(tmp_path):
    m = models.train(_training(), "logreg", small_cfg(tmp_path), seed=0)
    new = pd.DataFrame(
        {
            "url_key": [0, 10_000, 10_001, 10_002],
            "label": [1, 0, 0, 1],
            "domain_key": [-1, 5, 999, 5],
            "url": ["u"] * 4,
        }
    )
    assert models.exclude_seen(new, m)["url_key"].tolist() == [10_001, 10_002]


def test_hgb_trains_and_unknown_kind_raises(tmp_path):
    cfg = small_cfg(tmp_path)
    cfg["features"]["svd_components"] = 8
    cfg["model"]["hgb"]["max_iter"] = 30
    df = _training()
    m = models.train(df, "hgb", cfg, seed=0)
    s = models.score(m, df)
    assert s[df.label == 1].mean() > s[df.label == 0].mean() + 0.3
    assert m.val is not None and set(m.val.columns) == {"label", "score", "group"}
    with pytest.raises(ValueError, match="kind"):
        models.train(df, "svm", cfg, seed=0)


def test_logreg_uses_engineered_and_text_features(tmp_path):
    cfg = small_cfg(tmp_path)
    m = models.train(_training(), "logreg", cfg, seed=0)
    x = m.pipe.transform(_training().head(3))
    from src.features import ENGINEERED

    assert x.shape[1] == len(ENGINEERED) + len(m.pipe.vec.char.vocabulary_) + len(
        m.pipe.vec.tok.vocabulary_
    )


def test_sample_weight_column_changes_the_fit(tmp_path):
    cfg = small_cfg(tmp_path)
    df = _training()
    plain = models.train(df, "logreg", cfg, seed=0)
    heavy = models.train(
        df.assign(sample_weight=np.where(df.label == 1, 5.0, 1.0)), "logreg", cfg, seed=0
    )
    assert (
        models.score(heavy, df)[df.label == 1].mean()
        > models.score(plain, df)[df.label == 1].mean()
    )


def test_groups_handle_rows_flipped_to_the_other_class():
    df = pd.DataFrame(
        {
            "label": [1, 1, 0, 0],
            "campaign_key": pd.array([7, pd.NA, pd.NA, pd.NA], dtype="Int64"),
            "domain_key": pd.array([pd.NA, pd.NA, 3, pd.NA], dtype="Int64"),
            "url_key": [10, 11, 12, 13],
        }
    )
    assert list(models._groups(df)) == ["c7", "u11", "d3", "u13"]
