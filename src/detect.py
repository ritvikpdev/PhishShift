"""Null, z-scores, CUSUM, threshold calibration and alarms (design 4.5)."""

import numpy as np
import pandas as pd

from src.log import get_logger

log = get_logger("detect")
WEEKS_PER_BUDGET = 26


def fit_null(ref_signals: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """Mean and sd (ddof 1) of each signal column over the reference weeks."""
    return {
        c: (float(ref_signals[c].mean()), float(ref_signals[c].std(ddof=1))) for c in ref_signals
    }


def zscores(sig: dict[str, float], null: dict[str, tuple[float, float]]) -> dict[str, float]:
    """(value - mean) / sd per signal in both; NaN when the null sd is 0 or missing."""
    out = {}
    for k, v in sig.items():
        if k not in null:
            continue
        mean, sd = null[k]
        out[k] = (v - mean) / sd if sd and np.isfinite(sd) and sd > 0 else float("nan")
    return out


def drift_score(z: dict[str, float], signals: list[str]) -> float:
    """Mean z over `signals` (NaN entries ignored)."""
    vals = [z[s] for s in signals if s in z and np.isfinite(z[s])]
    return float(np.mean(vals)) if vals else float("nan")


def lf_drift(drift_by_slice_ref: dict) -> float:
    """LF drift: the maximum drift score over (slice, reference) pairs."""
    vals = [v for v in drift_by_slice_ref.values() if np.isfinite(v)]
    return float(max(vals)) if vals else float("nan")


def cusum_step(c: float, z: float, k: float) -> float:
    """C_w = max(0, C_{w-1} + Z_w - k); a NaN z adds nothing."""
    return max(0.0, c + (z if np.isfinite(z) else 0.0) - k)


def cusum_series(z_series: pd.Series, k: float, h: float, reset_weeks=()) -> pd.DataFrame:
    """CUSUM over weeks: columns cusum, alarm. C resets to 0 after an alarm and at `reset_weeks`
    (retrains), before that week's z is added."""
    resets = set(reset_weeks)
    c, cs, alarms = 0.0, [], []
    for week, z in z_series.items():  # loop over weeks
        if week in resets:
            c = 0.0
        c = cusum_step(c, z, k)
        alarm = c > h
        cs.append(c)
        alarms.append(alarm)
        if alarm:
            c = 0.0
    return pd.DataFrame({"cusum": cs, "alarm": alarms}, index=z_series.index)


def _alarm_rate(z_list: list[pd.Series], k: float, h: float, rule: str) -> float:
    """Mean alarms per 26 weeks across series."""
    weeks = sum(len(z) for z in z_list)
    if rule == "cusum":
        n = sum(int(cusum_series(z, k, h)["alarm"].sum()) for z in z_list)
    else:
        n = sum(int((z.fillna(-np.inf) > h).sum()) for z in z_list)
    return n * WEEKS_PER_BUDGET / weeks if weeks else 0.0


def calibrate_h(
    z_series_list: list[pd.Series],
    k: float,
    max_alarms_per_26w: float,
    rule: str = "cusum",
    tol: float = 0.01,
) -> float:
    """Smallest threshold (CUSUM h, or plain tau for rule="threshold") whose mean alarm count on
    the null series is at most `max_alarms_per_26w` (bisection to `tol`)."""
    if rule not in ("cusum", "threshold"):
        raise ValueError(f"rule must be 'cusum' or 'threshold', got {rule!r}")
    lo, hi = 0.0, 1.0
    while _alarm_rate(z_series_list, k, hi, rule) > max_alarms_per_26w:
        lo, hi = hi, hi * 2
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if _alarm_rate(z_series_list, k, mid, rule) > max_alarms_per_26w:
            lo = mid
        else:
            hi = mid
    return hi


def tier_alarms(signals_df: pd.DataFrame, tier: str, thresholds: dict, cfg: dict) -> pd.Series:
    """Alarms for a detector tier (LF, LF+E1, FUSED, baseline:<name>). Built in step 9."""
    raise NotImplementedError("design step 9")


def lead_time(sig, drop, max_lag, block, n_perm, seed) -> pd.DataFrame:
    """Spearman lead-time test with block permutation. Built in step 9."""
    raise NotImplementedError("design step 9")
