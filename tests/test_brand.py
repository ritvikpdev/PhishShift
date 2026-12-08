import numpy as np
import pandas as pd
import pytest

from src import brand, models
from tests.synth import small_cfg
from tests.test_models import _training

BRANDS = ["apple", "paypal", "microsoft"]
GLYPHS = {"0": "o", "1": "l", "rn": "m"}


def test_brand_list_takes_first_labels_of_top_domains():
    top = pd.Series(["google.com", "x.com", "Apple.com", "paypal.com", "late.com"])
    assert brand.brand_list(top, top_n=4, min_len=4) == ["apple", "google", "paypal"]


def test_lookalike_flags_imitations_but_never_the_brand_itself():
    labels = pd.Series(["paypa1", "app1e", "paypal", "rnicrosoft", "weather", "paypall"])
    got = brand.lookalike(labels, BRANDS, GLYPHS, edit_ratio=0.2)
    assert got.tolist() == [1.0, 1.0, 0.0, 1.0, 0.0, 1.0]


def test_brand_features_outside_and_combo():
    df = pd.DataFrame(
        {
            "url": [
                "https://apple.com.login-verify.example/shop",
                "https://www.apple.com/shop/apple-watch",
                "https://paypal-secure.com/login",
                "https://news.example.org/review/paypal-fees",
                "https://weather.example.org/today",
            ],
            "registered_domain": [
                "login-verify.example",
                "apple.com",
                "paypal-secure.com",
                "example.org",
                "example.org",
            ],
        },
        index=[10, 11, 12, 13, 14],
    )
    f = brand.brand_features(df, BRANDS, GLYPHS, edit_ratio=0.2)
    assert f.index.tolist() == [10, 11, 12, 13, 14]
    assert f["brand_outside"].tolist() == [1.0, 0.0, 0.0, 1.0, 0.0]
    assert f["brand_combo"].tolist() == [0.0, 0.0, 1.0, 0.0, 0.0]
    assert f["brand_lookalike"].tolist() == [0.0] * 5


def test_train_with_plain_pipe_reproduces_models_train(tmp_path):
    cfg = small_cfg(tmp_path)
    df = _training()
    a = models.train(df, "logreg", cfg, seed=0)
    b = brand.train_with_pipe(df, "logreg", cfg, 0, models.FeaturePipe("logreg", cfg, 0))
    assert a.threshold == pytest.approx(b.threshold) and a.r_val == pytest.approx(b.r_val)
    np.testing.assert_allclose(models.score(a, df), models.score(b, df))


def test_brand_pipe_adds_three_columns(tmp_path):
    cfg = small_cfg(tmp_path)
    df = _training().assign(registered_domain="example.com")
    pipe = brand.BrandPipe("logreg", cfg, 0, BRANDS, {"homoglyphs": GLYPHS, "edit_ratio": 0.2})
    plain = models.FeaturePipe("logreg", cfg, 0).fit(df)
    assert pipe.fit(df).transform(df).shape[1] == plain.transform(df).shape[1] + 3
    m = brand.train_with_pipe(df, "logreg", cfg, 0, pipe)
    assert m.r_val > 0.8


def test_summary_counts_at_threshold():
    y = np.array([1, 1, 0, 0, 0, 0])
    s = np.array([0.9, 0.2, 0.8, 0.1, 0.1, 0.1])
    out = brand.summary(y, s, t=0.5, fpr=0.25)
    assert out["recall"] == 0.5 and out["fpr"] == 0.25 and out["precision"] == 0.5
    assert 0 < out["roc_auc"] <= 1 and out["n_phish"] == 2 and out["n_benign"] == 4


def test_paired_diff_is_zero_for_the_same_scores_and_checks_rows():
    d = pd.DataFrame(
        {"week_key": [1, 1, 2, 2], "label": [1, 0, 1, 0], "score": [0.9, 0.1, 0.4, 0.6]}
    )
    out = brand.paired_diff(d, 0.5, d, 0.5, n_boot=50, seed=0)
    assert out["recall_diff"] == 0 and out["recall_ci_lo"] == 0 and out["weeks"] == 2
    better = d.assign(score=[0.9, 0.1, 0.7, 0.1])
    assert brand.paired_diff(d, 0.5, better, 0.5, 50, 0)["recall_diff"] == 0.5
    with pytest.raises(ValueError, match="same test rows"):
        brand.paired_diff(d, 0.5, d.iloc[::-1], 0.5, 50, 0)
