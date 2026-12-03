"""Confirmation grid, replication and sensitivity; the full hypothesis report (design step 14).

Confirm grid (`inject.grids.confirm`): three runs, 5 families, step and ramp, 3 seeds, LF vs the
best core baseline. Stationary runs calibrate their own thresholds on null runs of their (mode,
model); the chronological run uses the step 9 thresholds (realistic, logreg) and injects into the
real stream with the family removed. Replication: H1 and the real-drift lead-time test on
Phishing.Database usable weeks (own 8-week training window, same benign source). Sensitivity: H1
with HuggingFace or UCI benign (label-checked in step 4) instead of Common Crawl; label delays 2
and 6 are covered in step 13. Writes data/processed/results/confirm_results.parquet,
hypothesis_report.parquet, hypothesis_{h2_confirm,h1_replication,h1_sensitivity}.json and
reports/{confirm,hypotheses}.md.
"""

import argparse
import json

import duckdb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src import (
    benign,
    campaigns,
    decay,
    detect,
    evaluate,
    experiment,
    inject,
    models,
    radar,
    streams,
)
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.static_sets import registered_domains
from src.warehouse import _key, path_bearing, week_keys

log = get_logger("run_14")
MODE, KIND = "realistic", "logreg"
DONOR_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.campaign_key, f.domain_key
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_campaign c USING (campaign_key)
WHERE f.label = 1 AND c.family_id = ?
ORDER BY f.url_key
"""


def run_name(run: dict) -> str:
    return f"{run['background']} {run['mode']} {run['model']} {run['rate']:.0%}"


def chrono_stream(cfg: dict, view: str) -> pd.DataFrame:
    root = repo_path(cfg["paths"]["processed"]) / "streams" / "chronological" / MODE / view
    df = pd.read_parquet(root)
    return df.assign(week_key=df["week_key"].astype("int64"))


def inject_all(setup, cache, runs, donors, rate, th, best, cfg) -> list[dict]:
    """Every (seed, type) at one rate: detection by LF and the best baseline."""
    grid, inj = cfg["inject"]["grids"]["confirm"], cfg["inject"]
    onset = setup.n_train + setup.n_ref + inj["onset_monitor_week"]
    out = []
    for s, later in runs.items():  # loop over seeds
        pre = experiment.run_table(setup, cache, later)
        pre = pre[pre["synthetic_week"] < onset]
        for ti, kind in enumerate(grid["types"]):
            injected = inject.inject(later, donors, kind, rate, onset, cfg, s * 1000 + ti * 100 + 7)
            horizon = inj["schedules"][kind]["horizon"]
            weeks = [
                w
                for w in sorted(injected["synthetic_week"].unique())
                if onset <= w <= onset + horizon
            ]
            post = experiment.run_table(setup, cache, injected, weeks)
            z = experiment.z_of(setup, pd.concat([pre, post], ignore_index=True))
            for det in ("LF", best):
                alarms = detect.tier_alarms(z, det, th, cfg)
                out.append(
                    {
                        "injection_type": kind,
                        "rate": rate,
                        "seed": s,
                        "detector": det,
                        **inject.detection(alarms, onset, horizon),
                    }
                )
    return out


def confirm_family(fam: int, run: dict, th: dict, best: str, cfg: dict) -> list[dict]:
    """One family of one confirm run: retrain without it, build backgrounds, inject, detect."""
    inj = cfg["inject"]
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    donors = con.execute(DONOR_SQL, [int(fam)]).df()
    if len(donors) < inj["min_family_size"]:
        raise RuntimeError(f"family {fam} has {len(donors)} donors: run `make families`")
    mode, kind = run["mode"], run["model"]
    if run["background"] == "stationary":
        setup = experiment.prepare(con, cfg, mode, kind, cfg["seed"], (fam,))
        runs = {
            s: experiment.later_weeks(
                streams.build_stationary_run(con, mode, cfg, cfg["seed"], s, (fam,))["monitored"],
                setup,
            )
            for s in inj["seeds"]
        }
    else:  # chronological: the real stream without the family; seeds vary the injection only
        fam_of = con.execute("SELECT campaign_key, family_id FROM dim_campaign").df()
        drop_keys = set(fam_of.loc[fam_of["family_id"] == fam, "campaign_key"])
        train, mon = chrono_stream(cfg, "training"), chrono_stream(cfg, "monitored")
        weeks = sorted(mon["week_key"].unique())
        keep = lambda d: d[~((d["label"] == 1) & d["campaign_key"].isin(drop_keys))]  # noqa: E731
        setup, later = experiment.setup_from_streams(
            experiment.positional_weeks(keep(train), weeks),
            experiment.positional_weeks(keep(mon), weeks),
            cfg,
            mode,
            kind,
            cfg["seed"],
        )
        runs = {s: later for s in inj["seeds"]}
    con.close()
    pool = pd.concat([*runs.values(), donors], ignore_index=True)
    cache = radar.UrlCache.build(setup.ref, pool)
    recs = inject_all(setup, cache, runs, donors, run["rate"], th, best, cfg)
    log.info("confirm %s family %s: %d records", run_name(run), fam, len(recs))
    return [{**r, "family_id": int(fam), "run": run_name(run)} for r in recs]


def confirm(cfg: dict, best: str, fams: list[int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Thresholds per run (own null calibration, or step 9 for the chronological run), then
    every (run, family) in parallel."""
    runs = cfg["inject"]["grids"]["confirm"]["runs"]
    res_dir = repo_path(cfg["paths"]["results"])
    step9 = pd.read_parquet(res_dir / "thresholds.parquet")
    step9 = step9[step9["detector"].isin(["LF", best])].assign(mode=MODE, model=KIND)

    def calib(run: dict) -> pd.DataFrame:
        if run["background"] != "stationary":
            return step9.assign(run=run_name(run), source="step 9")
        con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
        th = experiment.null_thresholds(con, cfg, run["mode"], run["model"], ["LF", best])
        con.close()
        return th.assign(run=run_name(run), source="own null runs")

    ths = Parallel(n_jobs=cfg["compute"]["grid_jobs"])(delayed(calib)(r) for r in runs)
    th_df = pd.concat(ths, ignore_index=True)
    jobs = []
    for run in runs:
        t = th_df[th_df["run"] == run_name(run)]
        th = dict(zip(t["detector"], t["threshold"], strict=True))
        jobs += [delayed(confirm_family)(f, run, th, best, cfg) for f in fams]
    recs = Parallel(n_jobs=cfg["compute"]["grid_jobs"])(jobs)
    res = pd.DataFrame([r for rs in recs for r in rs])
    return res, th_df


def h2_confirm(res: pd.DataFrame, best: str, cfg: dict) -> pd.DataFrame:
    rows = []
    for name, g in res.groupby("run", sort=False):
        r = evaluate.paired_delay_diff(
            g, "LF", best, "family_id", cfg["model"]["bootstrap_n"], cfg["seed"]
        )
        rows.append({"run": name, "baseline": best, **r, "lf_better": bool(r["ci_lo"] > 0)})
    return pd.DataFrame(rows)


def replication(cfg: dict) -> tuple[dict, pd.DataFrame]:
    """H1 and lead time on Phishing.Database usable weeks (realistic logreg, 8-week training)."""
    r, c = cfg["replication"], cfg["campaigns"]
    n = cfg["modes"][MODE]["chronological_phish_per_week"]
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    study = set(week_keys(con))
    pdb = pd.read_parquet(
        repo_path(cfg["paths"]["interim"]) / "phish" / "phishing_database.parquet"
    )
    pdb = path_bearing(pdb[pdb["week_key"].isin(study)], "phishing.database")
    counts = pdb.groupby("week_key").size()
    weeks = sorted(int(w) for w in counts.index[timeline_usable(counts, r)])
    ph = streams_phish(pdb[pdb["week_key"].isin(weeks)], n, c, cfg["seed"])
    views = {}
    for view, wk in (("training", weeks[: r["train_weeks"]]), ("monitored", weeks)):
        b = streams.build_chronological_run(con, MODE, cfg, cfg["seed"], wk, view, phish_per_week=n)
        views[view] = pd.concat(
            [ph[ph["week_key"].isin(wk)], b[b["label"] == 0]], ignore_index=True
        )
    con.close()
    setup, later = experiment.setup_from_streams(
        experiment.positional_weeks(views["training"], weeks),
        experiment.positional_weeks(views["monitored"], weeks),
        cfg,
        MODE,
        KIND,
        cfg["seed"],
    )
    m, model = cfg["model"], setup.model
    weekly = decay.weekly_metrics(
        model, later, "synthetic_week", m["fpr"], m["bootstrap_n"], cfg["seed"]
    )
    last = later[later["synthetic_week"] > len(weeks) - m["h1_last_weeks"]]
    h1 = decay.h1_statistic(model, last, m["bootstrap_n"], cfg["seed"])
    cache = radar.UrlCache.build(setup.ref, later)
    z = experiment.z_of(setup, experiment.run_table(setup, cache, later))
    drop = (model.r_val - weekly.set_index("synthetic_week")["recall_fixed"]).reindex(z.index)
    d = cfg["detect"]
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
    facts = {
        "weeks": len(weeks),
        "first_week": weeks[0],
        "last_week": weeks[-1],
        "phishing_urls": int(len(ph)),
        "phish_per_week": int(n),
        "train_weeks": int(r["train_weeks"]),
        "monitored_weeks": int(len(z)),
        "h1": h1,
    }
    log.info(
        "replication: %d usable weeks, H1 %.3f supported=%s",
        len(weeks),
        h1["value"],
        h1["supported"],
    )
    return facts, lead


def timeline_usable(counts: pd.Series, r: dict) -> pd.Series:
    from src.timeline import usable_weeks

    return usable_weeks(counts, r["min_urls_per_week"], r["max_week_factor"])


def streams_phish(pdb: pd.DataFrame, n: int, c: dict, seed: int) -> pd.DataFrame:
    """`n` URLs a week with campaign (near-duplicate groups of the sample), keys and label 1."""
    from src.timeline import weekly_subsample

    ph = weekly_subsample(pdb, n, seed).reset_index(drop=True)
    camp = campaigns.campaign_groups(ph["url"], c["shingle"], c["jaccard"], c["num_perm"], seed)
    return pd.DataFrame(
        {
            "url_key": _key(ph["url"]),
            "url": ph["url"].to_numpy(),
            "label": 1,
            "week_key": ph["week_key"].astype("int64").to_numpy(),
            "campaign_key": _key("pdb:" + camp.astype(str)),
            "domain_key": _key(registered_domains(ph["url"])),
        }
    )


def static_sensitivity(cfg: dict) -> dict:
    """H1 with each static set's benign (label-checked, in scope) replacing Common Crawl benign:
    same phishing, same weekly benign counts, domains split once into train and eval groups."""
    m, b = cfg["model"], cfg["benign"]
    train, mon = chrono_stream(cfg, "training"), chrono_stream(cfg, "monitored")
    weeks = sorted(mon["week_key"].unique())
    out = {}
    for name in ("huggingface", "uci"):
        st = pd.read_parquet(repo_path(cfg["paths"]["interim"]) / "static" / f"{name}.parquet")
        n_benign = int((st["label"] == 0).sum())
        st = path_bearing(st[st["label"] == 0], f"{name} benign").drop_duplicates("url")
        if st.empty:
            out[name] = {"skipped": f"0 of {n_benign:,} benign URLs are in scope (all root-only)"}
            log.warning("sensitivity %s skipped: %s", name, out[name]["skipped"])
            continue
        dom = registered_domains(st["url"])
        uniq = np.sort(dom.unique())
        rng = np.random.default_rng([cfg["seed"], 5])
        group = pd.Series(
            np.where(rng.random(len(uniq)) < b["train_domain_share"], "train", "eval"), index=uniq
        )
        pool = pd.DataFrame(
            {
                "url_key": _key(st["url"]),
                "url": st["url"].to_numpy(),
                "label": 0,
                "campaign_key": pd.array([pd.NA] * len(st), dtype="Int64"),
                "domain_key": _key(dom),
                "group": group.reindex(dom.to_numpy()).to_numpy(),
            }
        )

        def swap(df: pd.DataFrame, grp: str, seed: int, pool: pd.DataFrame = pool) -> pd.DataFrame:
            sizes = df[df["label"] == 0].groupby("week_key").size()
            drawn = streams._benign_weeks(
                pool[pool["group"] == grp].drop(columns="group").reset_index(drop=True),
                sizes.tolist(),
                sizes.index.tolist(),
                np.random.default_rng([seed, 6]),
            ).rename(columns={"week": "week_key"})
            return pd.concat([df[df["label"] == 1], drawn], ignore_index=True)

        tr, mo = swap(train, "train", cfg["seed"]), swap(mon, "eval", cfg["seed"] + 1)
        model = models.train(tr, KIND, cfg, cfg["seed"])
        later = mo[mo["week_key"].isin(weeks[cfg["layout"]["train_weeks"] :])]
        weekly = decay.weekly_metrics(
            model, later, "week_key", m["fpr"], m["bootstrap_n"], cfg["seed"]
        )
        last = mo[mo["week_key"].isin(weeks[-m["h1_last_weeks"] :])]
        out[name] = decay.h1_statistic(model, last, m["bootstrap_n"], cfg["seed"]) | {
            "fpr_median": float(weekly["fpr_fixed"].median()),
            "benign_pool": int(len(pool)),
        }
        log.info(
            "sensitivity %s: H1 %.3f supported=%s", name, out[name]["value"], out[name]["supported"]
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reuse-confirm", action="store_true", help="reuse the saved confirm grid results"
    )
    args = parser.parse_args()
    cfg = load_config()
    res_dir, out = repo_path(cfg["paths"]["results"]), repo_path("reports")
    with track("14_confirm", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        core = pd.read_parquet(res_dir / "injection_results.parquet")
        base = core[core["detector"].str.startswith("baseline:")]
        best = base.groupby("detector")["censored_delay"].mean().idxmin()
        picked = json.loads((out / "rules_families.json").read_text())["families"]["picked"]
        fams = picked[: cfg["inject"]["grids"]["confirm"]["n_families"]]
        if args.reuse_confirm:  # rerun replication and sensitivity only
            res = pd.read_parquet(res_dir / "confirm_results.parquet")
            prev = json.loads((res_dir / "hypothesis_h2_confirm.json").read_text())
            th_df = pd.DataFrame(prev["thresholds"])
        else:
            res, th_df = confirm(cfg, best, fams)
            res = res.assign(grid="confirm", benign_status=prov["status"])
            res.to_parquet(res_dir / "confirm_results.parquet", index=False)
        h2c = h2_confirm(res, best, cfg)
        conf = {
            "provenance": prov,
            "best_baseline": best,
            "families": fams,
            "confirm": h2c.to_dict("records"),
            "thresholds": th_df.to_dict("records"),
        }
        (res_dir / "hypothesis_h2_confirm.json").write_text(
            json.dumps(conf, indent=2, default=str) + "\n"
        )
        rep, lead = replication(cfg)
        rep = {"provenance": prov} | rep
        (res_dir / "hypothesis_h1_replication.json").write_text(
            json.dumps(rep, indent=2, default=str) + "\n"
        )
        lead.assign(run_id="replication").to_parquet(
            res_dir / "lead_time_replication.parquet", index=False
        )
        sens = {"provenance": prov, "h1": static_sensitivity(cfg)}
        (res_dir / "hypothesis_h1_sensitivity.json").write_text(
            json.dumps(sens, indent=2, default=str) + "\n"
        )
        report = evaluate.hypothesis_report(res_dir)
        report.to_parquet(res_dir / "hypothesis_report.parquet", index=False)
        (out / "confirm.json").write_text(
            json.dumps(
                {"confirm": conf, "replication": rep, "sensitivity": sens}, indent=2, default=str
            )
            + "\n"
        )
        (out / "confirm.md").write_text(render(prov, res, h2c, th_df, rep, lead, sens))
        (out / "hypotheses.md").write_text(render_report(prov, report))
        log.info("confirm: %s", h2c[["run", "mean", "ci_lo", "lf_better"]].to_dict("records"))


def render(prov, res, h2c, th_df, rep, lead, sens) -> str:
    power = (
        res.groupby(["run", "injection_type", "detector"])
        .agg(
            power=("detected", "mean"),
            censored_delay=("censored_delay", "mean"),
            pre_onset_alarms=("pre_onset_alarms", "mean"),
        )
        .reset_index()
    )
    ok = lead.dropna(subset=["rho"])
    best_lag = ok.loc[ok.groupby("signal")["rho"].idxmax()][["signal", "lag", "rho", "p_perm"]]
    h1r = rep["h1"]
    sens_cols = ["r_val", "recall_last", "value", "ci_lo", "ci_hi", "supported", "fpr_median"]
    sens_t = pd.DataFrame(
        [
            {"benign": k, **{c: v.get(c) for c in sens_cols}, "skipped": v.get("skipped", "")}
            for k, v in sens["h1"].items()
        ]
    )
    th_cols = ["run", "source", "detector", "threshold", "null_alarms_per_26w_check"]
    return "\n".join(
        [
            "# Step 14: confirmation, replication, sensitivity",
            "",
            f"Benign data: **{prov['status']}** (source `{prov['source']}`, {prov['n_crawls']} of "
            f"{prov['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            "## Confirm grid (H2 across mode, model and the real background)",
            "",
            "LF vs the best core baseline; 5 families x step/ramp x 3 seeds per run. Mean "
            "censored delay difference (baseline minus LF; > 0 means LF is faster), 95% CI by "
            "resampling families:",
            "",
            markdown_table(h2c, digits=3),
            "Thresholds (stationary runs: calibrated on their own null runs; chronological run: "
            "step 9):",
            "",
            markdown_table(th_df[[c for c in th_cols if c in th_df]], digits=2),
            markdown_table(power, digits=3),
            "## Replication on Phishing.Database (H1 and lead time)",
            "",
            f"{rep['weeks']} usable weeks ({rep['first_week']} to {rep['last_week']}), "
            f"{rep['phishing_urls']:,} phishing URLs ({rep['phish_per_week']} a week), "
            f"own {rep['train_weeks']}-week training window, "
            "same Common Crawl benign. Weeks are taken in order; gaps between usable weeks are "
            "skipped.",
            "",
            f"- H1: validation recall {h1r['r_val']:.3f}, last-13-week recall "
            f"{h1r['recall_last']:.3f}, difference {h1r['value']:.3f} (95% CI {h1r['ci_lo']:.3f} "
            f"to {h1r['ci_hi']:.3f}); supported: {h1r['supported']}.",
            "- Lead time, best lag per detector:",
            "",
            markdown_table(best_lag, digits=3),
            "## Sensitivity: static-set benign instead of Common Crawl (H1)",
            "",
            "Same phishing and weekly benign counts; benign from HuggingFace or UCI (label meaning "
            "checked in step 4), domains split once into train and eval groups. These sets have no "
            "dates, so their benign does not drift: the change in recall comes from phishing.",
            "",
            markdown_table(sens_t, digits=3),
            "Label delay 2 and 6 weeks: see the step 13 report.",
        ]
    )


def render_report(prov: dict, report: pd.DataFrame) -> str:
    return "\n".join(
        [
            "# Hypothesis report (H1 to H4)",
            "",
            f"Benign data: **{prov['status']}** (source `{prov['source']}`, {prov['n_crawls']} of "
            f"{prov['n_crawls_window']} crawls). Provisional numbers are not findings. LF results "
            "(H2) are listed before results that use canary labels (H3).",
            "",
            markdown_table(report, digits=3),
        ]
    )


if __name__ == "__main__":
    main()
