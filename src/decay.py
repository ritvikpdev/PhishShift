"""Model decay over time (H1): weekly recall with CIs and the H1 statistic (design 0, 4.1)."""

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from src.metrics import block_bootstrap, recall_at_fpr, recall_at_threshold
from src.models import TrainedModel, exclude_seen, score


def weekly_metrics(
    model: TrainedModel, stream: pd.DataFrame, week_col: str, fpr: float, n_boot: int, seed: int
) -> pd.DataFrame:
    """Per week, after dropping rows seen in training: recall at the fixed threshold with a
    campaign-block bootstrap CI, recall at `fpr` (ranking view), FPR at the threshold, PR-AUC."""
    ev = exclude_seen(stream, model)
    ev = ev.assign(score=score(model, ev))
    rows = []
    for week, g in ev.groupby(week_col, sort=True):  # loop over weeks
        y, s = g["label"].to_numpy(), g["score"].to_numpy()
        ph = g[g["label"] == 1]
        fixed = lambda yy, ss: recall_at_threshold(yy, ss, model.threshold)  # noqa: E731
        est, lo, hi = (
            block_bootstrap(
                fixed,
                ph["label"].to_numpy(),
                ph["score"].to_numpy(),
                ph["campaign_key"].to_numpy(),
                n_boot,
                seed,
            )
            if len(ph)
            else (np.nan, np.nan, np.nan)
        )
        both = (y == 1).any() and (y == 0).any()
        rows.append(
            {
                week_col: int(week),
                "n_phish": int((y == 1).sum()),
                "n_benign": int((y == 0).sum()),
                "recall_fixed": est,
                "ci_lo": lo,
                "ci_hi": hi,
                "recall_at_1fpr": recall_at_fpr(y, s, fpr) if both else np.nan,
                "fpr_fixed": float(np.mean(s[y == 0] > model.threshold))
                if (y == 0).any()
                else np.nan,
                "pr_auc": float(average_precision_score(y, s)) if both else np.nan,
            }
        )
    return pd.DataFrame(rows)


def h1_statistic(
    model: TrainedModel, last: pd.DataFrame, n_boot: int, seed: int
) -> dict[str, float]:
    """Validation recall minus recall over `last` (the final weeks), both at the fixed threshold.

    95% CI from resampling validation groups and the last weeks' phishing campaigns independently.
    Supported (design H1) when the CI lies above 0.
    """
    val = model.val
    v_ph = val[val["label"] == 1]
    l_ph = exclude_seen(last, model)
    l_ph = l_ph[l_ph["label"] == 1]
    l_s = score(model, l_ph)
    t = model.threshold
    rng = np.random.default_rng(seed)

    def resample(groups: np.ndarray) -> np.ndarray:
        uniq, inv = np.unique(groups, return_inverse=True)
        counts = rng.multinomial(len(uniq), np.full(len(uniq), 1 / len(uniq)))
        return np.repeat(np.arange(len(groups)), counts[inv])

    v_hit = (v_ph["score"].to_numpy() > t).astype(float)
    l_hit = (l_s > t).astype(float)
    v_groups, l_groups = v_ph["group"].to_numpy(), l_ph["campaign_key"].to_numpy()
    diffs = np.empty(n_boot)
    for i in range(n_boot):  # loop over bootstrap draws
        diffs[i] = v_hit[resample(v_groups)].mean() - l_hit[resample(l_groups)].mean()
    recall_last = float(l_hit.mean())
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {
        "r_val": float(v_hit.mean()),
        "recall_last": recall_last,
        "value": float(v_hit.mean() - recall_last),
        "ci_lo": float(lo),
        "ci_hi": float(hi),
        "supported": bool(lo > 0),
        "n_val_phish": int(len(v_ph)),
        "n_last_phish": int(len(l_ph)),
    }
