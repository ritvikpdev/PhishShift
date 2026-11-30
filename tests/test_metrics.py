import numpy as np
import pytest

from src import metrics


def test_threshold_and_recall():
    benign = np.arange(100) / 100  # 0.00 .. 0.99
    t = metrics.calibrate_threshold(benign, 0.01)
    assert np.mean(benign > t) <= 0.01
    y = np.r_[np.zeros(100), np.ones(4)]
    s = np.r_[benign, [0.995, 0.999, 0.5, 0.2]]
    assert metrics.recall_at_threshold(y, s, t) == 0.5
    assert metrics.recall_at_fpr(y, s, 0.01) == 0.5


def test_prevalence_precision():
    assert metrics.prevalence_precision(0.9, 0.01, 0.01) == pytest.approx(0.009 / (0.009 + 0.0099))


def test_psi_zero_for_same_distribution_and_positive_for_shift():
    rng = np.random.default_rng(0)
    a = rng.normal(size=5000)
    edges = np.quantile(a, np.linspace(0, 1, 11))
    assert metrics.psi(a, a, edges, 1e-6) == pytest.approx(0.0)
    assert metrics.psi(a, a + 1, edges, 1e-6) > 0.5


def test_block_bootstrap_seeded_and_brackets_estimate():
    rng = np.random.default_rng(1)
    y = np.r_[np.zeros(200), np.ones(50)]
    s = np.r_[rng.random(200) * 0.5, rng.random(50) * 0.5 + 0.4]
    groups = np.r_[np.arange(200), 1000 + np.arange(50) // 5]  # phishing in campaigns of 5
    fn = lambda yy, ss: metrics.recall_at_threshold(yy, ss, 0.6)  # noqa: E731
    a = metrics.block_bootstrap(fn, y, s, groups, n=200, seed=3)
    assert a == metrics.block_bootstrap(fn, y, s, groups, n=200, seed=3)
    assert a[1] <= a[0] <= a[2]
