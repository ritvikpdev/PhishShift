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


def computable(z_series_list: list[pd.Series]) -> bool:
    """Whether any null series has a finite z (a constant signal has none)."""
    return any(np.isfinite(np.asarray(z, dtype=float)).any() for z in z_series_list)


def calibrate_h(
    z_series_list: list[pd.Series],
    k: float,
    max_alarms_per_26w: float,
    rule: str = "cusum",
    tol: float = 0.01,
) -> float:
    """Smallest threshold (CUSUM h, or plain tau for rule="threshold") whose mean alarm count on
    the null series is at most `max_alarms_per_26w` (bisection to `tol`).

    NaN when the detector is not computable on the null (no finite z in any series: the signal is
    constant, so its null sd is 0); a NaN threshold never alarms."""
    if rule not in ("cusum", "threshold"):
        raise ValueError(f"rule must be 'cusum' or 'threshold', got {rule!r}")
    if not computable(z_series_list):
        return float("nan")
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


LF_SIGNALS = ("s1", "s2", "s3", "s4", "d1")
LF_SLICES = ("risky", "novel")
BASELINES = ("b1", "b2", "b3", "s1", "s2", "s3")
SIGNAL_COLUMNS = ("s1", "s2", "s3", "s4", "d1", "e1", "b1", "b2", "b3")


def z_table(signal_table: pd.DataFrame, ref_weeks: list, week_col: str) -> pd.DataFrame:
    """Wide z-scores per week: column `z_<slice>_<reference>_<signal>` for every signal, using a
    null (mean, sd) fitted on `ref_weeks` only; plus `e1` and `e1_drop` (reference-mean E1 minus
    this week's whole-stream E1)."""
    values = [c for c in SIGNAL_COLUMNS if c in signal_table.columns]
    wide = signal_table.pivot_table(
        index=week_col, columns=["slice", "reference"], values=values, dropna=False
    )
    wide.columns = [f"{sl}_{rf}_{sig}" for sig, sl, rf in wide.columns]
    ref = wide.loc[wide.index.isin(ref_weeks)]
    null = fit_null(ref)
    z = pd.DataFrame(
        {f"z_{c}": (wide[c] - null[c][0]) / null[c][1] if null[c][1] > 0 else np.nan for c in wide},
        index=wide.index,
    )
    e1 = wide["whole_anchor_e1"]
    z["e1"] = e1
    z["e1_drop"] = e1.loc[e1.index.isin(ref_weeks)].mean() - e1
    return z.sort_index()


def detector_series(z: pd.DataFrame, detector: str) -> pd.Series:
    """The weekly statistic a detector feeds to its CUSUM.

    "LF": max over (risky | novel) x (anchor | recent) of the mean z of S1-S4 and D1.
    "baseline:<sig>": the whole-stream, anchor-reference z of one signal (B1-B3, S1-S3).
    Ablations ("lf:<variant>") are added in step 10.
    """
    if detector == "LF":
        parts = [
            z[[f"z_{sl}_{rf}_{sig}" for sig in LF_SIGNALS]].mean(axis=1, skipna=True)
            for sl in LF_SLICES
            for rf in ("anchor", "recent")
        ]
        return pd.concat(parts, axis=1).max(axis=1, skipna=True).rename(detector)
    if detector.startswith("baseline:"):
        return z[f"z_whole_anchor_{detector.split(':', 1)[1]}"].rename(detector)
    if detector in z.columns:  # a raw z column such as z_c1
        return z[detector].rename(detector)
    if detector.startswith("lf:"):
        return _lf_variant(z, detector.split(":", 1)[1]).rename(detector)
    raise ValueError(f"unknown detector {detector!r}")


#: LF ablations (design 4.8): (slices, references, signals). no_cusum: LF with a plain threshold.
LF_VARIANTS = {
    "no_slice": (("whole",), ("anchor", "recent"), ("s1", "s2", "s3", "d1")),
    "risky_only": (("risky",), ("anchor", "recent"), LF_SIGNALS),
    "novel_only": (("novel",), ("anchor", "recent"), LF_SIGNALS),
    "no_s4": (LF_SLICES, ("anchor", "recent"), ("s1", "s2", "s3", "d1")),
    "no_d1": (LF_SLICES, ("anchor", "recent"), ("s1", "s2", "s3", "s4")),
    "no_cusum": (LF_SLICES, ("anchor", "recent"), LF_SIGNALS),
    "anchor_only": (LF_SLICES, ("anchor",), LF_SIGNALS),
    "s1_only": (LF_SLICES, ("anchor", "recent"), ("s1",)),
    "s2_only": (LF_SLICES, ("anchor", "recent"), ("s2",)),
    "s3_only": (LF_SLICES, ("anchor", "recent"), ("s3",)),
}


def _lf_variant(z: pd.DataFrame, variant: str) -> pd.Series:
    slices, refs, sigs = LF_VARIANTS[variant]
    parts = [
        z[[f"z_{sl}_{rf}_{sig}" for sig in sigs]].mean(axis=1, skipna=True)
        for sl in slices
        for rf in refs
    ]
    return pd.concat(parts, axis=1).max(axis=1, skipna=True)


def tier_alarms(signals_df: pd.DataFrame, tier: str, thresholds: dict, cfg: dict) -> pd.Series:
    """Weekly alarms (bool) for a tier, from the `z_table` of the weeks to monitor.

    LF and baseline:<sig>: CUSUM of `detector_series` above its calibrated threshold.
    LF+E1: an LF alarm in a week whose E1 dropped by more than `detect.recall_drop_d`.
    FUSED: an LF alarm or a canary alarm (CUSUM of `z_c1`), each with its own threshold
    (`FUSED:LF`, `FUSED:canary`), calibrated so FUSED as a whole meets the false-alarm cap.
    """
    d = cfg["detect"]
    if tier == "FUSED":
        lf = cusum_series(detector_series(signals_df, "LF"), d["cusum_k"], thresholds["FUSED:LF"])
        can = cusum_series(signals_df["z_c1"], d["cusum_k"], thresholds["FUSED:canary"])
        return (lf["alarm"] | can["alarm"]).rename(tier)
    base = "LF" if tier == "LF+E1" else tier
    series = detector_series(signals_df, base)
    if tier == "lf:no_cusum":
        alarms = series.fillna(-np.inf) > thresholds[base]
        return alarms.rename(tier)
    alarms = cusum_series(series, d["cusum_k"], thresholds[base])["alarm"]
    if tier == "LF+E1":
        alarms = alarms & (signals_df["e1_drop"] > d["recall_drop_d"])
    return alarms.rename(tier)


def lead_time(
    sig: pd.Series, drop: pd.Series, max_lag: int, block: int, n_perm: int, seed: int
) -> pd.DataFrame:
    """Spearman between a signal at week w and the recall drop at w + lag, lag 0..max_lag.

    p-value from `n_perm` permutations of `drop` in blocks of `block` weeks (keeps short-range
    autocorrelation): share of permuted |rho| >= observed |rho|.
    """
    from scipy.stats import spearmanr

    s, dr = sig.to_numpy(dtype=float), drop.to_numpy(dtype=float)
    n = len(s)
    rng = np.random.default_rng(seed)
    starts = np.arange(0, n, block)
    rows = []
    for lag in range(max_lag + 1):  # loop over lags
        x, y = s[: n - lag], dr[lag:]
        ok = np.isfinite(x) & np.isfinite(y)
        rho = spearmanr(x[ok], y[ok]).statistic if ok.sum() > 2 else np.nan
        hits = 0
        for _ in range(n_perm):  # loop over permutations
            order = np.concatenate(
                [np.arange(b, min(b + block, n)) for b in rng.permutation(starts)]
            )
            yp = dr[order][lag:]
            okp = np.isfinite(x) & np.isfinite(yp)
            if okp.sum() > 2 and abs(spearmanr(x[okp], yp[okp]).statistic) >= abs(rho):
                hits += 1
        rows.append({"lag": lag, "rho": float(rho), "p_perm": (hits + 1) / (n_perm + 1)})
    return pd.DataFrame(rows)
