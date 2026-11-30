"""Label-free performance estimates (design 4.3: E1, D1)."""

import numpy as np
import pandas as pd

from src.metrics import psi


def estimated_recall(cal_scores: np.ndarray, t: float) -> float:
    """E1: sum of calibrated p above t over the sum of all p (expected recall at t)."""
    p = np.asarray(cal_scores)
    total = p.sum()
    return float(p[p > t].sum() / total) if total > 0 else float("nan")


def model_aware_drift(
    ref_feats: pd.DataFrame, now_feats: pd.DataFrame, weights: pd.Series, bins: dict
) -> float:
    """D1: PSI per feature weighted by |model weight|, over the features in `weights`.

    `bins` maps feature -> bin edges (fitted on the reference); a missing entry uses deciles of the
    reference column.
    """
    w = weights.abs()
    vals = []
    for f in w.index:  # loop over features, not rows
        edges = bins.get(f)
        if edges is None:
            edges = np.unique(np.quantile(ref_feats[f], np.linspace(0, 1, 11)))
        if len(edges) < 2:
            vals.append(0.0)
            continue
        vals.append(psi(ref_feats[f].to_numpy(), now_feats[f].to_numpy(), edges, 1e-6))
    return float(np.dot(w.to_numpy(), vals) / w.sum()) if w.sum() > 0 else 0.0
