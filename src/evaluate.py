"""Injection-grid statistics and the hypothesis report (design 0, 4.8)."""

import numpy as np
import pandas as pd


def censored_delay(results: pd.DataFrame, horizons: dict) -> pd.Series:
    """Delay if detected within the type's horizon, else horizon + 1."""
    h = results["injection_type"].map(lambda t: horizons[t]["horizon"])
    return results["delay_weeks"].where(results["detected"], h + 1).astype(float)


def paired_diff(
    results: pd.DataFrame,
    value: str,
    by: str,
    a: str,
    b: str,
    key: list[str],
    cluster: str,
    n_boot: int,
    seed: int,
) -> dict:
    """Mean of `value` (b - a), rows with `by` == a vs `by` == b paired on `key`, with a cluster
    bootstrap (resampling `cluster` values) 95% CI and a two-sided bootstrap p-value."""
    va = results[results[by] == a].set_index(key)[value]
    vb = results[results[by] == b].set_index(key)[value]
    diff = (vb - va).dropna().rename("diff").reset_index()
    if diff.empty:
        nan = float("nan")
        return {"mean": nan, "ci_lo": nan, "ci_hi": nan, "p": nan, "n_pairs": 0}
    groups = diff.groupby(cluster)["diff"]
    sums, counts = groups.sum().to_numpy(), groups.size().to_numpy()
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for i in range(n_boot):  # loop over bootstrap draws (clusters with replacement)
        pick = rng.integers(0, len(sums), len(sums))
        boots[i] = sums[pick].sum() / counts[pick].sum()
    lo, hi = np.percentile(boots, [2.5, 97.5])
    p = float(min(1.0, 2 * min((boots <= 0).mean(), (boots >= 0).mean())))
    return {
        "mean": float(diff["diff"].mean()),
        "ci_lo": float(lo),
        "ci_hi": float(hi),
        "p": max(p, 1 / n_boot),
        "n_pairs": int(len(diff)),
    }


def paired_delay_diff(
    results: pd.DataFrame, detector_a: str, detector_b: str, cluster: str, n_boot: int, seed: int
) -> dict:
    """Mean of censored delay (b - a) paired by (family, type, rate, seed), with a cluster
    bootstrap (resampling `cluster` values) 95% CI and a two-sided bootstrap p-value."""
    key = ["family_id", "injection_type", "rate", "seed"]
    return paired_diff(
        results, "censored_delay", "detector", detector_a, detector_b, key, cluster, n_boot, seed
    )


def holm(pvalues: pd.Series) -> pd.Series:
    """Holm-adjusted p-values (monotone, capped at 1)."""
    p = pvalues.sort_values()
    m = len(p)
    adj = (p * np.arange(m, 0, -1)).cummax().clip(upper=1.0)
    return adj.reindex(pvalues.index)


def hypothesis_report(results_dir) -> pd.DataFrame:
    """H1-H4 rows from the result files present in `results_dir` (statistic, CI, supported)."""
    raise NotImplementedError("assembled in step 14; H1 and H2 rows come from their steps")
