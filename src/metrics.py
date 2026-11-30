"""Evaluation metrics (design 4.1). Scores are higher-is-phishing; a URL is flagged when s > t."""

from collections.abc import Callable

import numpy as np


def calibrate_threshold(benign_scores: np.ndarray, fpr: float) -> float:
    """Smallest threshold with at most `fpr` of benign scores above it."""
    return float(np.quantile(np.asarray(benign_scores), 1 - fpr, method="higher"))


def recall_at_threshold(y: np.ndarray, s: np.ndarray, t: float) -> float:
    """Share of phishing (y == 1) scored above `t`."""
    y, s = np.asarray(y), np.asarray(s)
    pos = s[y == 1]
    return float(np.mean(pos > t)) if len(pos) else float("nan")


def recall_at_fpr(y: np.ndarray, s: np.ndarray, fpr: float) -> float:
    """Recall with the threshold set on these benign scores at `fpr` (ranking view; uses labels)."""
    y, s = np.asarray(y), np.asarray(s)
    return recall_at_threshold(y, s, calibrate_threshold(s[y == 0], fpr))


def prevalence_precision(tpr: float, fpr: float, pi: float) -> float:
    """Precision at phishing prevalence `pi`: TPR*pi / (TPR*pi + FPR*(1 - pi))."""
    denom = tpr * pi + fpr * (1 - pi)
    return float(tpr * pi / denom) if denom > 0 else float("nan")


def block_bootstrap(
    fn: Callable[[np.ndarray, np.ndarray], float],
    y: np.ndarray,
    s: np.ndarray,
    groups: np.ndarray,
    n: int,
    seed: int,
) -> tuple[float, float, float]:
    """(estimate, 2.5%, 97.5%) of fn(y, s), resampling whole groups with replacement.

    Pass campaign ids for phishing and a unique id per benign URL.
    """
    y, s, groups = np.asarray(y), np.asarray(s), np.asarray(groups)
    uniq, codes = np.unique(groups, return_inverse=True)
    order = np.argsort(codes, kind="stable")
    bounds = np.searchsorted(codes[order], np.arange(len(uniq) + 1))
    rng = np.random.default_rng(seed)
    stats = np.empty(n)
    for i in range(n):  # loop over bootstrap draws, not rows
        pick = rng.integers(0, len(uniq), len(uniq))
        idx = np.concatenate([order[bounds[g] : bounds[g + 1]] for g in pick])
        stats[i] = fn(y[idx], s[idx])
    lo, hi = np.nanpercentile(stats, [2.5, 97.5])
    return float(fn(y, s)), float(lo), float(hi)


def psi(ref: np.ndarray, now: np.ndarray, bins: np.ndarray, eps: float) -> float:
    """Population stability index of `now` against `ref` over bin edges `bins`."""
    p = np.histogram(ref, bins=bins)[0] / max(len(ref), 1) + eps
    q = np.histogram(now, bins=bins)[0] / max(len(now), 1) + eps
    return float(np.sum((q - p) * np.log(q / p)))
