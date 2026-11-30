"""Shared machinery for stationary experiments (calibration, injection grids).

`prepare` trains once per (mode, model, base seed, excluded families) and fits the reference on
the fixed anchor weeks; `run_table` turns any run's later weeks into a signal table using a
`UrlCache`, so each URL's signal inputs are computed once.
"""

from dataclasses import dataclass

import pandas as pd
from scipy import sparse

from src import canary, detect, models, radar
from src.log import get_logger
from src.streams import build_stationary_run, drop_labels

log = get_logger("experiment")
DETECTORS = ["LF", *[f"baseline:{b}" for b in detect.BASELINES]]


@dataclass
class Setup:
    """A trained model with its reference and the fixed training/anchor weeks."""

    mode: str
    kind: str
    model: models.TrainedModel
    ref: radar.Reference
    anchor: pd.DataFrame
    anchor_x: sparse.csr_matrix
    n_train: int
    n_ref: int


def prepare(con, cfg: dict, mode: str, kind: str, base_seed: int, exclude_families=()) -> Setup:
    """Train on the base seed's training weeks and fit the reference on its anchor weeks."""
    lay = cfg["layout"]
    run = build_stationary_run(con, mode, cfg, base_seed, base_seed, tuple(exclude_families))
    mon = run["monitored"]
    anchor = drop_labels(mon[mon["synthetic_week"] <= lay["train_weeks"]]).reset_index(drop=True)
    model = models.train(run["training"], kind, cfg, base_seed)
    rules = radar.fit_rules(run["training"], cfg)
    ref = radar.Reference.fit(anchor, model, rules, cfg, mode)
    return Setup(
        mode=mode,
        kind=kind,
        model=model,
        ref=ref,
        anchor=anchor,
        anchor_x=radar.encode(ref, anchor["url"]),
        n_train=lay["train_weeks"],
        n_ref=lay["ref_weeks"],
    )


def later_weeks(monitored: pd.DataFrame, setup: Setup) -> pd.DataFrame:
    """Rows after the anchor weeks."""
    return monitored[monitored["synthetic_week"] > setup.n_train].reset_index(drop=True)


def run_table(
    setup: Setup, cache: radar.UrlCache, later: pd.DataFrame, weeks: list | None = None
) -> pd.DataFrame:
    """Signal table (week x slice x reference) for `weeks` (default: every week in `later`);
    earlier weeks of `later` still serve as the recent reference. Labels are dropped."""
    rows_l, grams_l, x_l = cache.take(drop_labels(later))
    ref = setup.ref
    rows = pd.concat([ref.anchor_rows, rows_l], ignore_index=True)
    grams = sparse.vstack([ref.anchor_ngrams, grams_l], format="csr")
    x = sparse.vstack([setup.anchor_x, x_l], format="csr")
    weeks = sorted(later["synthetic_week"].unique()) if weeks is None else weeks
    return radar.run_signals(ref, rows, grams, None, weeks, x=x)


def canary_table(
    setup: Setup, cache: radar.UrlCache, later: pd.DataFrame, cfg: dict, seed: int, n_boot: int = 0
) -> pd.DataFrame:
    """Per week: C1 (blind-spot phishing share) and the stratified recall estimate (with a CI when
    `n_boot` > 0). Uses the true labels of `later` as the canary's answers."""
    c = cfg["canary"]
    rows, _, _ = cache.take(drop_labels(later))
    out = []
    for w in sorted(later["synthetic_week"].unique()):  # loop over weeks
        m = (later["synthetic_week"] == w).to_numpy()
        sample = canary.sample_canary(
            later[m].reset_index(drop=True),
            rows.loc[m, "score"].to_numpy(),
            rows.loc[m, "novelty"].to_numpy(),
            setup.ref,
            c["n_per_week"],
            c["stratified_share"],
            c["top_band_oversample"],
            seed * 1000 + int(w),
        )
        rec = (
            canary.canary_recall(
                sample, sample.attrs["band_sizes"], setup.model.threshold, n_boot, seed
            )
            if n_boot
            else (float("nan"),) * 3
        )
        out.append(
            {
                "synthetic_week": int(w),
                "c1": canary.blind_spot_rate(sample),
                "canary_recall": rec[0],
                "canary_lo": rec[1],
                "canary_hi": rec[2],
            }
        )
    return pd.DataFrame(out).set_index("synthetic_week")


def z_of(
    setup: Setup, table: pd.DataFrame, canary_weeks: pd.DataFrame | None = None
) -> pd.DataFrame:
    """z-scores with the null fitted on the reference weeks (the first `n_ref` weeks after the
    anchor); returns the monitored weeks only. With `canary_weeks`, adds `z_c1`."""
    ref_weeks = list(range(setup.n_train + 1, setup.n_train + setup.n_ref + 1))
    z = detect.z_table(table, ref_weeks, "synthetic_week")
    if canary_weeks is not None:
        c1 = canary_weeks["c1"]
        mean, sd = (
            c1.loc[c1.index.isin(ref_weeks)].mean(),
            c1.loc[c1.index.isin(ref_weeks)].std(ddof=1),
        )
        z["z_c1"] = ((c1 - mean) / sd if sd and sd > 0 else c1 * float("nan")).reindex(z.index)
    return z.loc[z.index > setup.n_train + setup.n_ref]
