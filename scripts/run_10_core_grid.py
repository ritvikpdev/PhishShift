"""Core injection grid: the headline H2 test (design step 10, section 4.8).

Stationary background, realistic mode, logreg. For each picked family: retrain with the family
removed, build `inject.seeds` background runs, inject the family as step and ramp drift at every
core rate, and record when each detector (LF, LF+E1, 6 baselines, LF ablations) alarms, at
thresholds calibrated on the null runs of step 9. H2: paired censored delay, baseline minus LF.
Writes data/processed/results/injection_results.parquet, reports/injection_core.{md,json} and
reports/figures/power_by_rate.png. Numbers carry the benign provenance.
"""

import json

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402

from src import benign, detect, evaluate, experiment, inject, radar  # noqa: E402
from src.config import load_config, repo_path  # noqa: E402
from src.log import get_logger  # noqa: E402
from src.runtime import track  # noqa: E402
from src.skeleton import markdown_table  # noqa: E402
from src.streams import build_stationary_run  # noqa: E402

log = get_logger("run_10")
MODE, KIND = "realistic", "logreg"
DONOR_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.campaign_key, f.domain_key
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_campaign c USING (campaign_key)
WHERE f.label = 1 AND c.family_id = ?
ORDER BY f.url_key
"""


def ablations(cfg: dict) -> list[str]:
    return [f"lf:{v}" for v in cfg["inject"]["grids"]["core"]["ablations"]]


def thresholds(cfg: dict) -> dict[str, float]:
    """Thresholds for every detector and ablation from the step 9 null runs (calibration seeds)."""
    d = cfg["detect"]
    null = pd.read_parquet(repo_path(cfg["paths"]["results"]) / "null_z.parquet")
    z = {s: g.drop(columns="seed").set_index("synthetic_week") for s, g in null.groupby("seed")}
    out = {}
    for det in [*experiment.DETECTORS, *ablations(cfg)]:
        rule = "threshold" if det == "lf:no_cusum" else "cusum"
        series = [detect.detector_series(z[s], det) for s in d["calib_seeds"]]
        out[det] = detect.calibrate_h(
            series, d["cusum_k"], d["max_false_alarms_per_26w"], rule, d["h_tol"]
        )
    return out


def run_family(fam: int, cfg: dict, th: dict) -> tuple[list[dict], list[dict]]:
    """Every (seed, type, rate) of one family, all detectors; plus the explanation (step 12) at
    LF's first alarm on step injections at `explain_min_rate` or more."""
    grid, inj = cfg["inject"]["grids"]["core"], cfg["inject"]
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    setup = experiment.prepare(con, cfg, MODE, KIND, cfg["seed"], (fam,))
    donors = con.execute(DONOR_SQL, [int(fam)]).df()
    if len(donors) < cfg["inject"]["min_family_size"]:
        raise RuntimeError(
            f"family {fam} has {len(donors)} donors in the warehouse: family ids are missing or "
            "stale; run `make families` after `make warehouse`"
        )
    runs = {
        s: experiment.later_weeks(
            build_stationary_run(con, MODE, cfg, cfg["seed"], s, (fam,))["monitored"], setup
        )
        for s in inj["seeds"]
    }
    con.close()
    cache = radar.UrlCache.build(setup.ref, pd.concat([*runs.values(), donors], ignore_index=True))
    onset = setup.n_train + setup.n_ref + inj["onset_monitor_week"]
    detectors = ["LF", "LF+E1", *experiment.DETECTORS[1:], *ablations(cfg)]
    ctx = experiment.explain_context(setup, donors, cfg)
    records, explained = [], []
    for s, later in runs.items():  # loop over seeds
        pre = experiment.run_table(setup, cache, later)
        pre = pre[pre["synthetic_week"] < onset]
        for ti, kind in enumerate(grid["types"]):
            for ri, rate in enumerate(grid["rates"]):
                injected = inject.inject(
                    later, donors, kind, rate, onset, cfg, s * 1000 + ti * 100 + ri
                )
                horizon = inj["schedules"][kind]["horizon"]
                # Detection only reads alarms up to onset + horizon; later weeks cannot change it.
                weeks = [
                    w
                    for w in sorted(injected["synthetic_week"].unique())
                    if onset <= w <= onset + horizon
                ]
                post = experiment.run_table(setup, cache, injected, weeks)
                z = experiment.z_of(setup, pd.concat([pre, post], ignore_index=True))
                for det in detectors:
                    alarms = detect.tier_alarms(z, det, th, cfg)
                    found = inject.detection(alarms, onset, horizon)
                    records.append(
                        {
                            "family_id": int(fam),
                            "injection_type": kind,
                            "rate": rate,
                            "seed": s,
                            "detector": det,
                            "threshold": th["LF" if det == "LF+E1" else det],
                            **found,
                        }
                    )
                    if det == "LF" and kind == "step" and rate >= cfg["explain"]["min_rate"]:
                        base = {"family_id": int(fam), "rate": rate, "seed": s}
                        if found["detected"]:
                            rec, ex = experiment.explain_alarm(
                                setup, cache, injected, onset + found["delay_weeks"], ctx, cfg
                            )
                            explained.append({**base, "lf_alarm": True, **rec, "examples": ex})
                        else:
                            explained.append({**base, "lf_alarm": False, "recovered": False})
    log.info("family %s done: %d records", fam, len(records))
    return records, explained


def h2(cfg: dict, res: pd.DataFrame, th: dict[str, float]) -> tuple[pd.DataFrame, bool]:
    """Paired censored delay (baseline minus LF) per baseline, family-cluster CI, Holm; the
    verdict covers computable baselines only (`evaluate.h2_verdict`)."""
    n_boot = cfg["model"]["bootstrap_n"]
    rows = []
    for b in experiment.DETECTORS[1:]:
        r = evaluate.paired_delay_diff(res, "LF", b, "family_id", n_boot, cfg["seed"])
        rows.append({"baseline": b, **r})
    out = pd.DataFrame(rows)
    out["p_holm"] = evaluate.holm(out.set_index("baseline")["p"]).to_numpy()
    out["lf_better"] = (out["mean"] > 0) & (out["ci_lo"] > 0) & (out["p_holm"] < 0.05)
    return evaluate.h2_verdict(out, th)


def figure(res: pd.DataFrame, path, status: str) -> None:
    dets = ["LF", *experiment.DETECTORS[1:]]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, kind in zip(axes, sorted(res["injection_type"].unique()), strict=False):
        p = res[res["injection_type"] == kind].groupby(["detector", "rate"])["detected"].mean()
        for det in dets:
            if det in p.index.get_level_values(0):
                ax.plot(
                    p[det].index * 100,
                    p[det].to_numpy(),
                    marker="o",
                    lw=2.4 if det == "LF" else 1.2,
                    label=det,
                )
        ax.set_title(f"{kind} injection")
        ax.set_xlabel("injected share of weekly phishing (%)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("detection power (alarm within the horizon)")
    axes[0].legend(frameon=False, fontsize=8)
    title = "Detection power vs injection rate, matched false-alarm rate"
    if status != "final":
        title += f"  ({status.upper()}: not a finding)"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    cfg = load_config()
    with track("10_core_grid", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        th = thresholds(cfg)
        picked = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"][
            "picked"
        ]
        jobs = [delayed(run_family)(f, cfg, th) for f in picked]
        records = Parallel(n_jobs=cfg["compute"]["grid_jobs"])(jobs)
        themes = pd.DataFrame([e for _, ex in records for e in ex])
        out_res = repo_path(cfg["paths"]["results"])
        themes.drop(columns="examples", errors="ignore").assign(
            benign_status=prov["status"]
        ).to_parquet(out_res / "themes.parquet", index=False)
        themes[["family_id", "rate", "seed", "examples"]].dropna().to_parquet(
            out_res / "theme_examples.parquet", index=False
        )  # defanged URLs: stays in data/, never in reports
        records = [r for r, _ in records]
        res = pd.DataFrame([r for rs in records for r in rs]).assign(
            grid="core",
            background="stationary",
            mode=MODE,
            model=KIND,
            benign_status=prov["status"],
            benign_source=prov["source"],
        )
        res.to_parquet(out_res / "injection_results.parquet", index=False)
        h2_table, supported = h2(cfg, res, th)
        power = res.pivot_table(
            index="detector", columns=["injection_type", "rate"], values="detected", aggfunc="mean"
        )
        delay = res.groupby("detector").agg(
            censored_delay=("censored_delay", "mean"),
            power=("detected", "mean"),
            pre_onset_alarms=("pre_onset_alarms", "mean"),
        )
        detected = (
            res.groupby(["detector", "family_id", "injection_type", "rate"])["detected"].mean()
            >= 2 / 3
        )
        mdr = (
            detected[detected]
            .reset_index()
            .groupby(["detector", "family_id", "injection_type"])["rate"]
            .min()
            .groupby("detector")
            .median()
        )
        delay["median_min_detectable_rate"] = mdr.reindex(delay.index)
        figs = repo_path(cfg["paths"]["figures"])
        figs.mkdir(parents=True, exist_ok=True)
        figure(res, figs / "power_by_rate.png", prov["status"])
        facts = {
            "provenance": prov,
            "h2_supported": supported,
            "h2": h2_table.to_dict("records"),
            "not_computable": sorted(d for d, h in th.items() if not np.isfinite(h)),
            "thresholds": th,
            "families": picked,
            "runs": int(res.groupby(["family_id", "injection_type", "rate", "seed"]).ngroups),
        }
        (out_res / "hypothesis_h2.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        out = repo_path("reports")
        (out / "injection_core.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "injection_core.md").write_text(render(facts, h2_table, delay, power))
        log.info("H2 supported=%s over %d runs", supported, facts["runs"])


def render(f: dict, h2t: pd.DataFrame, delay: pd.DataFrame, power: pd.DataFrame) -> str:
    p = f["provenance"]
    main_dets = ["LF", "LF+E1", *experiment.DETECTORS[1:]]
    core = delay.loc[[d for d in main_dets if d in delay.index]].reset_index()
    abl = delay.loc[[d for d in delay.index if d.startswith("lf:") or d == "LF"]].reset_index()
    pw = power.loc[[d for d in main_dets if d in power.index]]
    pw.columns = [f"{t} {r:.0%}" for t, r in pw.columns]
    verdict = "**supported**" if f["h2_supported"] else "**not supported**"
    return "\n".join(
        [
            "# Step 10: core injection grid (H2, headline)",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
            f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            "Stationary background, realistic mode (1:100), logreg; "
            f"{len(f['families'])} families x step/ramp x 4 rates x 3 seeds = {f['runs']} "
            "injected runs. Every detector's threshold gives at most 1 false alarm per 26 weeks "
            "on the null runs.",
            "",
            f"## H2: LF detects sooner than each baseline: {verdict}",
            "",
            "Mean censored delay difference (baseline minus LF; > 0 means LF is faster), 95% CI by "
            "resampling families, Holm-adjusted p.",
            "",
            markdown_table(h2t, digits=3),
            (
                "Not computable on the null (signal constant, so its null sd is 0; it never "
                f"alarms and is excluded from the verdict): {', '.join(f['not_computable'])}."
                if f["not_computable"]
                else ""
            ),
            "",
            "## Detectors",
            "",
            markdown_table(core, digits=3),
            "Detection power by injection type and rate:",
            "",
            markdown_table(pw.reset_index(), digits=2),
            "![power by rate](figures/power_by_rate.png)",
            "",
            "## LF ablations",
            "",
            markdown_table(abl, digits=3),
        ]
    )


if __name__ == "__main__":
    main()
