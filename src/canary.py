"""Canary labels: a stratified recall estimate and the blind-spot rate C1 (design 4.4).

Each week `n_per_week` URLs of the monitored stream are labeled (in a simulation: their true label).
Half are stratified by anchor-score decile (top band oversampled) for an unbiased recall estimate;
half come from the blind spot, URLs in the novel slice that the model scores below its threshold.
"""

import numpy as np
import pandas as pd


def band_edges(anchor_scores: np.ndarray, bands: int) -> np.ndarray:
    """Inner decile edges of the anchor scores (bands - 1 values)."""
    return np.quantile(anchor_scores, np.linspace(0, 1, bands + 1)[1:-1])


def sample_canary(
    df: pd.DataFrame,
    scores: np.ndarray,
    novelty: np.ndarray,
    ref,
    n: int,
    stratified_share: float,
    oversample: float,
    seed: int,
) -> pd.DataFrame:
    """One week's canary sample with columns canary_kind (stratified | blind_spot), score_band,
    score, label_true. `df` holds the week's rows with `label`; `ref` gives the anchor scores, the
    novel cutoff and the model threshold. Bands come from anchor-score deciles; the top band's
    sampling weight is `oversample`."""
    rng = np.random.default_rng(seed)
    bands = ref.cfg["canary"]["bands"]
    edges = band_edges(ref.anchor_rows["score"].to_numpy(), bands)
    band = np.searchsorted(edges, scores, side="right")
    weights = np.ones(bands)
    weights[-1] = oversample
    n_strat = int(round(n * stratified_share))
    alloc = np.floor(n_strat * weights / weights.sum()).astype(int)
    alloc[-1] += n_strat - alloc.sum()
    parts = []
    for b in range(bands):  # loop over bands
        idx = np.flatnonzero(band == b)
        k = min(alloc[b], len(idx))
        if k:
            parts.append(("stratified", b, rng.choice(idx, size=k, replace=False)))
    blind = np.flatnonzero((novelty > ref.cutoffs["novel"]) & (scores <= ref.model.threshold))
    k = min(n - n_strat, len(blind))
    if k:
        parts.append(("blind_spot", -1, rng.choice(blind, size=k, replace=False)))
    rows = [
        pd.DataFrame(
            {
                "canary_kind": kind,
                "score_band": b if kind == "stratified" else band[idx],
                "row": idx,
                "score": scores[idx],
                "label_true": df["label"].to_numpy()[idx],
            }
        )
        for kind, b, idx in parts
    ]
    cols = ["canary_kind", "score_band", "row", "score", "label_true"]
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=cols)
    out.attrs["band_sizes"] = np.bincount(band, minlength=bands)
    return out


def canary_recall(
    sample: pd.DataFrame, band_sizes: np.ndarray, t: float, n_boot: int, seed: int
) -> tuple[float, float, float]:
    """Stratified recall estimate at threshold `t` with a percentile-bootstrap 95% CI (resampling
    within bands): per band, estimated phishing above t and in total scale the sample by the band
    size. With few labels per band the estimate is unbiased but the interval undercovers (see
    `coverage_check`); report it as monitoring only."""
    s = sample[sample["canary_kind"] == "stratified"]
    if s.empty:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    draws = max(n_boot, 1)
    above_sum, total_sum = np.zeros(draws), np.zeros(draws)
    above_est = total_est = 0.0
    for b, g in s.groupby("score_band"):  # loop over bands (vectorised over bootstrap draws)
        phish = (g["label_true"] == 1).to_numpy(dtype=float)
        hit = phish * (g["score"].to_numpy() > t)
        size = float(band_sizes[int(b)])
        above_est += size * hit.mean()
        total_est += size * phish.mean()
        if n_boot:
            idx = rng.integers(0, len(g), size=(draws, len(g)))
            above_sum += size * hit[idx].mean(axis=1)
            total_sum += size * phish[idx].mean(axis=1)
    est = above_est / total_est if total_est > 0 else float("nan")
    if not n_boot:
        return est, float("nan"), float("nan")
    with np.errstate(invalid="ignore", divide="ignore"):
        boots = above_sum / total_sum
    ok = np.isfinite(boots)
    lo, hi = np.percentile(boots[ok], [2.5, 97.5]) if ok.any() else (np.nan, np.nan)
    return float(est), float(lo), float(hi)


def coverage_check(
    n_rows: int, prevalence: float, n: int, cfg_canary: dict, runs: int, seed: int
) -> dict:
    """Synthetic check of the stratified estimate (design step 11 acceptance): share of `runs`
    samples whose 95% CI covers the true recall, and the mean estimate vs the truth."""
    rng = np.random.default_rng(seed)
    n_phish = max(1, int(round(n_rows * prevalence)))
    scores = np.concatenate([rng.beta(1, 8, n_rows - n_phish), rng.beta(6, 2, n_phish)])
    labels = np.r_[np.zeros(n_rows - n_phish), np.ones(n_phish)].astype(int)
    t = float(np.quantile(scores[labels == 0], 0.99))
    truth = float((scores[labels == 1] > t).mean())
    edges = np.quantile(scores, np.linspace(0, 1, cfg_canary["bands"] + 1)[1:-1])
    band = np.searchsorted(edges, scores, side="right")
    sizes = np.bincount(band, minlength=cfg_canary["bands"])
    w = np.ones(cfg_canary["bands"])
    w[-1] = cfg_canary["top_band_oversample"]
    alloc = np.floor(n * w / w.sum()).astype(int)
    alloc[-1] += n - alloc.sum()
    hits, ests = 0, []
    for r in range(runs):  # loop over synthetic samples
        idx = np.concatenate(
            [
                rng.choice(np.flatnonzero(band == b), alloc[b], replace=False)
                for b in range(len(alloc))
            ]
        )
        smp = pd.DataFrame(
            {
                "canary_kind": "stratified",
                "score_band": band[idx],
                "score": scores[idx],
                "label_true": labels[idx],
            }
        )
        est, lo, hi = canary_recall(smp, sizes, t, cfg_canary["n_boot"], seed + r)
        ests.append(est)
        hits += bool(lo <= truth <= hi)
    return {
        "truth": truth,
        "mean_estimate": float(np.nanmean(ests)),
        "coverage": hits / runs,
        "runs": runs,
        "prevalence": prevalence,
        "n": n,
    }


def blind_spot_rate(sample: pd.DataFrame) -> float:
    """C1: share of phishing among the blind-spot canary rows (NaN if there are none)."""
    b = sample[sample["canary_kind"] == "blind_spot"]
    return float((b["label_true"] == 1).mean()) if len(b) else float("nan")


def canary_labels(df, scores, novelty, ref, cfg_canary, seed, week_col) -> pd.DataFrame:
    """The rows of `df` the canary labels each week (true labels; they join the next retrain,
    design 4.4). `scores` and `novelty` are aligned with `df`; per-week seeds match
    `experiment.canary_table` (seed * 1000 + week), so both see the same canary sample. A row
    drawn by both halves appears once."""
    scores, novelty = np.asarray(scores), np.asarray(novelty)
    df = df.reset_index(drop=True)
    parts = []
    for w in sorted(df[week_col].unique()):  # loop over weeks
        idx = np.flatnonzero((df[week_col] == w).to_numpy())
        sample = sample_canary(
            df.iloc[idx].reset_index(drop=True),
            scores[idx],
            novelty[idx],
            ref,
            cfg_canary["n_per_week"],
            cfg_canary["stratified_share"],
            cfg_canary["top_band_oversample"],
            seed * 1000 + int(w),
        )
        parts.append(idx[np.unique(sample["row"].to_numpy(dtype=int))])  # a URL is labeled once
    take = np.concatenate(parts) if parts else np.array([], dtype=int)
    return df.iloc[take].reset_index(drop=True)
