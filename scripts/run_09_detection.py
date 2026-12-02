"""Null, threshold calibration, tiers, real drift and lead time (design step 9).

Thresholds: for (realistic, logreg), every detector's CUSUM threshold is calibrated on the
stationary null runs (`detect.calib_seeds`) to at most `max_false_alarms_per_26w`, then checked
on `detect.check_seeds`. Real drift: the chronological signal table from step 8 with those
thresholds; lead time against the step 6 recall drop. Writes data/processed/results/
{thresholds,real_drift_alarms,lead_time}.parquet and reports/detection.{md,json}.
"""

import json

import duckdb
import pandas as pd

from src import benign, detect, experiment, radar
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.streams import build_stationary_run

log = get_logger("run_09")
MODE, KIND = "realistic", "logreg"


def null_series(cfg: dict, con) -> tuple[experiment.Setup, dict[int, pd.DataFrame]]:
    """z-tables of the monitored weeks for every calibration and check seed."""
    d = cfg["detect"]
    setup = experiment.prepare(con, cfg, MODE, KIND, cfg["seed"])
    seeds = d["calib_seeds"] + d["check_seeds"]
    runs = {
        s: experiment.later_weeks(
            build_stationary_run(con, MODE, cfg, cfg["seed"], s)["monitored"], setup
        )
        for s in seeds
    }
    cache = radar.UrlCache.build(setup.ref, pd.concat(runs.values(), ignore_index=True))
    log.info("url cache: %d distinct URLs for %d null runs", len(cache.pos), len(runs))
    return setup, {
        s: experiment.z_of(
            setup,
            experiment.run_table(setup, cache, r),
            experiment.canary_table(setup, cache, r, cfg, s),
        )
        for s, r in runs.items()
    }


def calibrate(cfg: dict, z: dict[int, pd.DataFrame]) -> pd.DataFrame:
    d = cfg["detect"]
    rows = []
    for det in experiment.DETECTORS:
        calib = [detect.detector_series(z[s], det) for s in d["calib_seeds"]]
        check = [detect.detector_series(z[s], det) for s in d["check_seeds"]]
        h = detect.calibrate_h(
            calib, d["cusum_k"], d["max_false_alarms_per_26w"], "cusum", d["h_tol"]
        )
        rows.append(
            {
                "mode": MODE,
                "model": KIND,
                "detector": det,
                "rule": "cusum",
                "threshold": h,
                "null_alarms_per_26w_calib": detect._alarm_rate(calib, d["cusum_k"], h, "cusum"),
                "null_alarms_per_26w_check": detect._alarm_rate(check, d["cusum_k"], h, "cusum"),
            }
        )
    # FUSED = LF or canary: each gets half the false-alarm budget; checked jointly below.
    half = d["max_false_alarms_per_26w"] * d["fused_split"]
    for name, col in (("FUSED:LF", "LF"), ("FUSED:canary", "z_c1")):
        calib = [detect.detector_series(z[s], col) for s in d["calib_seeds"]]
        h = detect.calibrate_h(calib, d["cusum_k"], half, "cusum", d["h_tol"])
        rows.append(
            {
                "mode": MODE,
                "model": KIND,
                "detector": name,
                "rule": "cusum",
                "threshold": h,
                "null_alarms_per_26w_calib": detect._alarm_rate(calib, d["cusum_k"], h, "cusum"),
                "null_alarms_per_26w_check": float("nan"),
            }
        )
    th = {r["detector"]: r["threshold"] for r in rows}
    fused = {}
    for group in ("calib_seeds", "check_seeds"):
        n = sum(int(detect.tier_alarms(z[s], "FUSED", th, cfg).sum()) for s in d[group])
        fused[group] = n * detect.WEEKS_PER_BUDGET / sum(len(z[s]) for s in d[group])
    rows.append(
        {
            "mode": MODE,
            "model": KIND,
            "detector": "FUSED",
            "rule": "cusum (LF or canary)",
            "threshold": float("nan"),
            "null_alarms_per_26w_calib": fused["calib_seeds"],
            "null_alarms_per_26w_check": fused["check_seeds"],
        }
    )
    return pd.DataFrame(rows)


def real_drift(cfg: dict, thresholds: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Alarms per tier and lead time on the chronological realistic logreg run."""
    lay, d = cfg["layout"], cfg["detect"]
    res = repo_path(cfg["paths"]["results"])
    sig = pd.read_parquet(res / "radar_signals.parquet")
    sig = sig[(sig["background"] == "chronological") & (sig["mode"] == MODE)].rename(
        columns={"week": "week_key"}
    )
    weeks = sorted(sig["week_key"].unique())
    z = detect.z_table(sig.drop(columns=["phase"]), weeks[: lay["ref_weeks"]], "week_key")
    z = z.loc[weeks[lay["ref_weeks"] :]]
    alarms = pd.DataFrame(
        {
            t: detect.tier_alarms(z, t, thresholds, cfg)
            for t in ["LF", "LF+E1", *experiment.DETECTORS[1:]]
        }
    )
    wm = pd.read_parquet(res / "weekly_metrics.parquet")
    wm = wm[(wm["mode"] == MODE) & (wm["model"] == KIND)].set_index("week_key")
    dec = json.loads((repo_path("reports") / "decay.json").read_text())["h1"][f"{MODE} {KIND}"]
    drop = (dec["r_val"] - wm["recall_fixed"]).reindex(z.index)
    lead = pd.concat(
        [
            detect.lead_time(
                detect.detector_series(z, det),
                drop,
                d["lead_max_lag"],
                d["perm_block"],
                d["n_perm"],
                cfg["seed"],
            ).assign(signal=det)
            for det in experiment.DETECTORS
        ],
        ignore_index=True,
    )
    return alarms, lead


def main() -> None:
    cfg = load_config()
    with track("09_detection", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
        _, z = null_series(cfg, con)
        con.close()
        res = repo_path(cfg["paths"]["results"])
        res.mkdir(parents=True, exist_ok=True)
        pd.concat([df.assign(seed=s) for s, df in z.items()]).reset_index().to_parquet(
            res / "null_z.parquet", index=False
        )
        th = calibrate(cfg, z)
        thresholds = dict(zip(th["detector"], th["threshold"], strict=True))
        alarms, lead = real_drift(cfg, thresholds)
        res = repo_path(cfg["paths"]["results"])
        th.assign(benign_status=prov["status"]).to_parquet(res / "thresholds.parquet", index=False)
        alarms.reset_index().to_parquet(res / "real_drift_alarms.parquet", index=False)
        lead.assign(run_id="lead", mode=MODE).to_parquet(res / "lead_time.parquet", index=False)
        counts = alarms.sum().astype(int).to_dict()
        first = {t: (int(alarms.index[alarms[t]][0]) if alarms[t].any() else None) for t in alarms}
        facts = {
            "provenance": prov,
            "thresholds": th.to_dict("records"),
            "real_drift_alarms": counts,
            "first_alarm_week": first,
            "cap": cfg["detect"]["max_false_alarms_per_26w"],
        }
        out = repo_path("reports")
        (out / "detection.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "detection.md").write_text(render(facts, th, alarms, lead))
        log.info(
            "thresholds %s; real-drift alarms %s",
            {k: round(v, 2) for k, v in thresholds.items()},
            counts,
        )


def render(f: dict, th: pd.DataFrame, alarms: pd.DataFrame, lead: pd.DataFrame) -> str:
    p = f["provenance"]
    ok = lead.dropna(subset=["rho"])
    best = ok.loc[ok.groupby("signal")["rho"].idxmax()][["signal", "lag", "rho", "p_perm"]]
    undefined = sorted(set(lead["signal"]) - set(ok["signal"]))
    nan_th = sorted(th.loc[th["threshold"].isna() & (th["detector"] != "FUSED"), "detector"])
    real = pd.DataFrame(
        {
            "tier": list(f["real_drift_alarms"]),
            "alarms": list(f["real_drift_alarms"].values()),
            "first_alarm_week": pd.array(
                [f["first_alarm_week"][t] for t in f["real_drift_alarms"]], dtype="Int64"
            ),
        }
    )
    return "\n".join(
        [
            "# Step 9: null, threshold calibration, real drift, lead time",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
            f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            "## Thresholds (matched false-alarm rate)",
            "",
            "Each detector's CUSUM threshold is the smallest giving at most "
            f"{f['cap']} alarm per 26 monitored weeks on the stationary null runs (calibration "
            "seeds), checked on separate seeds.",
            "",
            markdown_table(th.drop(columns=["mode", "model", "rule"]), digits=2),
            (
                "No threshold (signal constant on the null, so its null sd is 0; it never "
                f"alarms): {', '.join(nan_th)}. LF averages only its finite signals."
                if nan_th
                else ""
            ),
            "",
            "## Real drift (chronological realistic run)",
            "",
            "Alarms over the monitored weeks with the calibrated thresholds. These are real-drift "
            "alarms, not false alarms: the chronological stream contains real drift (H1).",
            "",
            markdown_table(real),
            "## Lead time (signal at week w vs recall drop at w + lag)",
            "",
            "Best lag per detector (Spearman rho; block-permutation p):",
            "",
            markdown_table(best, digits=3),
            (f"Undefined (constant signal): {', '.join(undefined)}." if undefined else ""),
        ]
    )


if __name__ == "__main__":
    main()
