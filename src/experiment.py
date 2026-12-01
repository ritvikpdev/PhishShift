"""Shared machinery for stationary experiments (calibration, injection grids).

`prepare` trains once per (mode, model, base seed, excluded families) and fits the reference on
the fixed anchor weeks; `run_table` turns any run's later weeks into a signal table using a
`UrlCache`, so each URL's signal inputs are computed once.
"""

from dataclasses import dataclass

import numpy as np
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
    training: pd.DataFrame | None = None  # labeled training rows (retrain supply, step 13)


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
        training=run["training"],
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


def _slice_mask(setup: Setup, rows: pd.DataFrame) -> pd.Series:
    """Rows in the risky or the novel slice (the URLs that can raise an LF alarm)."""
    c = setup.ref.cutoffs
    return (rows["score"] > c["risky"]) | (rows["novelty"] > c["novel"])


def slice_context(setup: Setup, cfg: dict) -> dict:
    """Transactions of the anchor's risky and novel slices, and the transaction arguments."""
    from src import features

    r, f = setup.ref.rules, cfg["features"]
    args = (r["bins"], r["vocab"], f["sensitive_keywords"], cfg["shared_hosts"])
    tx_anchor = features.transactions(setup.anchor, *args)
    mask = _slice_mask(setup, setup.ref.anchor_rows).to_numpy()
    return {
        "tx_ref": [t for t, m in zip(tx_anchor, mask, strict=True) if m],
        "tx_anchor": tx_anchor,
        "args": args,
    }


def explain_context(setup: Setup, donors: pd.DataFrame, cfg: dict) -> dict:
    """Once per family: transactions of the anchor's slices and the family signature (top items by
    growth from the whole anchor to the donors; evaluation only)."""
    from src import explain, features

    ctx = slice_context(setup, cfg)
    sample = donors.sample(n=min(len(donors), 5000), random_state=cfg["seed"])
    signature = explain.family_signature(
        features.transactions(sample, *ctx["args"]),
        ctx["tx_anchor"],
        cfg["explain"]["signature_items"],
    )
    return {"tx_ref": ctx["tx_ref"], "signature": signature, "args": ctx["args"]}


def alarm_themes(
    setup: Setup, cache: radar.UrlCache, stream: pd.DataFrame, alarm_week: int, ctx: dict, cfg: dict
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int]:
    """Themes in the risky and novel slices over the `explain.window_weeks` weeks of `stream`
    ending at `alarm_week` (by position, so ISO week keys work too). Returns (slice rows, themes,
    significant patterns, number of emerging patterns)."""
    from src import explain, features, patterns

    e = cfg["explain"]
    col = radar._week_col(stream)
    weeks = [w for w in sorted(stream[col].unique()) if w <= alarm_week][-e["window_weeks"] :]
    window = stream[stream[col].isin(weeks)].reset_index(drop=True)
    rows, _, _ = cache.take(drop_labels(window))
    now = window[_slice_mask(setup, rows).to_numpy()].reset_index(drop=True)
    tx_now = features.transactions(now, *ctx["args"])
    ep = patterns.emerging_patterns(
        ctx["tx_ref"],
        tx_now,
        e["min_support"],
        e["min_count"],
        e["min_growth"],
        cfg["patterns"]["max_len"],
    )
    sig = explain.significant_patterns(ep, e["fdr_q"])
    themes = explain.group_themes(sig, tx_now, e["theme_jaccard"], e["examples"])
    return now, themes, sig, int(len(ep))


def explain_alarm(
    setup: Setup,
    cache: radar.UrlCache,
    injected: pd.DataFrame,
    alarm_week: int,
    ctx: dict,
    cfg: dict,
) -> tuple[dict, list[str]]:
    """Emerging patterns in the slices over the `explain.window_weeks` weeks ending at the alarm,
    FDR-filtered and merged into themes; whether a theme recovers the injected family. Returns a
    record and up to `explain.examples` defanged example URLs of the best theme."""
    from src import explain
    from src.url_parser import defang

    e = cfg["explain"]
    now, themes, sig, n_patterns = alarm_themes(setup, cache, injected, alarm_week, ctx, cfg)
    n_sig = int(len(sig))
    injected_mask = now["is_injected"].to_numpy(dtype=bool)
    prec = [injected_mask[t].mean() if len(t) else 0.0 for t in themes["rows"]]
    best = int(np.argmax(prec)) if prec else None
    record = {
        "alarm_week": int(alarm_week),
        "slice_urls": int(len(now)),
        "patterns": n_patterns,
        "significant": n_sig,
        "themes": int(len(themes)),
        "signature": " & ".join(ctx["signature"]),
        "best_theme_items": " & ".join(themes["items"].iloc[best]) if best is not None else "",
        "best_theme_precision": float(prec[best]) if best is not None else 0.0,
        "best_theme_share": float(themes["share"].iloc[best]) if best is not None else 0.0,
        "recovered": explain.theme_recovered(
            themes, ctx["signature"], injected_mask, e["min_theme_precision"]
        ),
    }
    examples = (
        [defang(now["url"].iloc[i]) for i in themes["example_rows"].iloc[best]]
        if best is not None
        else []
    )
    return record, examples


def setup_from_streams(
    training: pd.DataFrame, monitored: pd.DataFrame, cfg: dict, mode: str, kind: str, seed: int
) -> tuple[Setup, pd.DataFrame]:
    """A Setup from any pair of streams on a 1-based `synthetic_week` axis (chronological
    confirm, replication): train on `training`, fit the reference on the first `train_weeks`
    monitored weeks (unlabeled). Returns (setup, the later monitored weeks)."""
    lay = cfg["layout"]
    mon = monitored.drop(columns=["week_key"], errors="ignore")
    anchor = drop_labels(mon[mon["synthetic_week"] <= lay["train_weeks"]]).reset_index(drop=True)
    model = models.train(training, kind, cfg, seed)
    rules = radar.fit_rules(training, cfg)
    ref = radar.Reference.fit(anchor, model, rules, cfg, mode)
    setup = Setup(
        mode=mode,
        kind=kind,
        model=model,
        ref=ref,
        anchor=anchor,
        anchor_x=radar.encode(ref, anchor["url"]),
        n_train=lay["train_weeks"],
        n_ref=lay["ref_weeks"],
        training=training,
    )
    return setup, later_weeks(mon, setup)


def positional_weeks(df: pd.DataFrame, weeks: list[int]) -> pd.DataFrame:
    """Map ISO `week_key` to a 1-based `synthetic_week` by position in `weeks` (rows of other
    weeks are dropped)."""
    pos = {w: i + 1 for i, w in enumerate(weeks)}
    out = df[df["week_key"].isin(pos)]
    return out.assign(synthetic_week=out["week_key"].map(pos).astype("int64")).reset_index(
        drop=True
    )


def null_thresholds(con, cfg: dict, mode: str, kind: str, detectors: list[str]) -> pd.DataFrame:
    """Calibrate each detector's CUSUM threshold on the stationary null runs of (mode, kind)
    (`detect.calib_seeds`, at most `max_false_alarms_per_26w`), checked on `detect.check_seeds`
    (the step 9 rule for any mode and model). Columns: mode, model, detector, threshold,
    null_alarms_per_26w_calib, null_alarms_per_26w_check."""
    d = cfg["detect"]
    setup = prepare(con, cfg, mode, kind, cfg["seed"])
    seeds = d["calib_seeds"] + d["check_seeds"]
    runs = {
        s: later_weeks(build_stationary_run(con, mode, cfg, cfg["seed"], s)["monitored"], setup)
        for s in seeds
    }
    cache = radar.UrlCache.build(setup.ref, pd.concat(runs.values(), ignore_index=True))
    z = {s: z_of(setup, run_table(setup, cache, r)) for s, r in runs.items()}
    rows = []
    for det in detectors:
        calib = [detect.detector_series(z[s], det) for s in d["calib_seeds"]]
        check = [detect.detector_series(z[s], det) for s in d["check_seeds"]]
        h = detect.calibrate_h(
            calib, d["cusum_k"], d["max_false_alarms_per_26w"], "cusum", d["h_tol"]
        )
        rows.append(
            {
                "mode": mode,
                "model": kind,
                "detector": det,
                "threshold": h,
                "null_alarms_per_26w_calib": detect._alarm_rate(calib, d["cusum_k"], h, "cusum"),
                "null_alarms_per_26w_check": detect._alarm_rate(check, d["cusum_k"], h, "cusum"),
            }
        )
    log.info(
        "null thresholds (%s, %s): %s", mode, kind, {r["detector"]: r["threshold"] for r in rows}
    )
    return pd.DataFrame(rows)
