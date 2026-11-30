"""Canary, FUSED tier and the stress grid: H3 (design step 11, section 4.8).

Stationary realistic logreg. Families = the first `stress.n_families` picked families. Types:
slow (16-week ramp) and benign (benign rows replaced by HuggingFace benign URLs) per family; mixed
(two families at half the rate each) per consecutive pair. Detectors: LF, FUSED (LF or canary,
thresholds from step 9) and the best baseline of the core grid. H3: FUSED faster than LF on slow
drift, FUSED within the false-alarm cap on the check seeds, FUSED alarming no more than LF on the
benign shift. Also the canary coverage check (step 11 acceptance). Writes
data/processed/results/stress_results.parquet and reports/stress.{md,json}.
"""

import json

import duckdb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src import benign, canary, evaluate, experiment, inject, radar
from src.config import load_config, repo_path
from src.detect import tier_alarms
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.static_sets import registered_domains
from src.streams import build_stationary_run
from src.warehouse import _key, path_bearing

log = get_logger("run_11")
MODE, KIND = "realistic", "logreg"
DONOR_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.campaign_key, f.domain_key
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_campaign c USING (campaign_key)
WHERE f.label = 1 AND c.family_id = ?
ORDER BY f.url_key
"""
HF_DONORS = 50_000  # HuggingFace benign URLs sampled as the benign-shift pool


def hf_benign(cfg: dict) -> pd.DataFrame:
    """HuggingFace benign URLs (label 0), in scope, keyed like warehouse URLs."""
    hf = pd.read_parquet(repo_path(cfg["paths"]["interim"]) / "static" / "huggingface.parquet")
    hf = path_bearing(hf[hf["label"] == 0], "hf benign").sample(
        n=HF_DONORS, random_state=cfg["seed"]
    )
    return pd.DataFrame(
        {
            "url_key": _key(hf["url"]),
            "url": hf["url"].to_numpy(),
            "label": 0,
            "campaign_key": pd.array([None] * len(hf), dtype="Int64"),
            "domain_key": _key(registered_domains(hf["url"])),
        }
    )


def run_unit(
    fams: tuple, kinds: list[str], cfg: dict, th: dict, best: str, hf: pd.DataFrame
) -> list[dict]:
    """One retrain without `fams`; every seed x kind; detectors LF, FUSED, best baseline."""
    inj = cfg["inject"]
    rate = inj["grids"]["stress"]["rates"][0]
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    setup = experiment.prepare(con, cfg, MODE, KIND, cfg["seed"], fams)
    donors = {f: con.execute(DONOR_SQL, [int(f)]).df() for f in fams}
    runs = {
        s: experiment.later_weeks(
            build_stationary_run(con, MODE, cfg, cfg["seed"], s, fams)["monitored"], setup
        )
        for s in inj["seeds"]
    }
    con.close()
    for f, d in donors.items():
        if len(d) < inj["min_family_size"]:
            raise RuntimeError(
                f"family {f} has {len(d)} donors: run `make families` after `make warehouse`"
            )
    pool = [*runs.values(), *donors.values()] + ([hf] if "benign" in kinds else [])
    cache = radar.UrlCache.build(setup.ref, pd.concat(pool, ignore_index=True))
    onset = setup.n_train + setup.n_ref + inj["onset_monitor_week"]
    records = []
    for s, later in runs.items():  # loop over seeds
        pre = experiment.run_table(setup, cache, later)
        pre = pre[pre["synthetic_week"] < onset]
        for ki, kind in enumerate(kinds):
            seed = s * 1000 + ki * 100
            if kind == "mixed":
                a, b = fams
                injected = inject.inject(later, donors[a], kind, rate / 2, onset, cfg, seed)
                injected = inject.inject(injected, donors[b], kind, rate / 2, onset, cfg, seed + 1)
            elif kind == "benign":
                injected = inject.inject(later, hf, kind, rate, onset, cfg, seed)
            else:
                injected = inject.inject(later, donors[fams[0]], kind, rate, onset, cfg, seed)
            horizon = inj["schedules"][kind]["horizon"]
            weeks = [
                w
                for w in sorted(injected["synthetic_week"].unique())
                if onset <= w <= onset + horizon
            ]
            post = experiment.run_table(setup, cache, injected, weeks)
            shown = injected[injected["synthetic_week"] <= onset + horizon]
            can = experiment.canary_table(setup, cache, shown, cfg, s)
            z = experiment.z_of(setup, pd.concat([pre, post], ignore_index=True), can)
            for det in ("LF", "FUSED", best):
                alarms = tier_alarms(z, det, th, cfg)
                records.append(
                    {
                        "family_id": int(fams[0]),
                        "families": "+".join(map(str, fams)),
                        "injection_type": kind,
                        "rate": rate,
                        "seed": s,
                        "detector": det,
                        **inject.detection(alarms, onset, horizon),
                    }
                )
    log.info("unit %s %s done", fams, kinds)
    return records


def main() -> None:
    cfg = load_config()
    g = cfg["inject"]["grids"]["stress"]
    res_dir = repo_path(cfg["paths"]["results"])
    with track("11_stress", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        th_df = pd.read_parquet(res_dir / "thresholds.parquet")
        th = {r.detector: r.threshold for r in th_df.itertuples() if pd.notna(r.threshold)}
        core = pd.read_parquet(res_dir / "injection_results.parquet")
        base = core[core["detector"].str.startswith("baseline:")]
        best = base.groupby("detector")["censored_delay"].mean().idxmin()
        picked = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"][
            "picked"
        ]
        fams = picked[: g["n_families"]]
        hf = hf_benign(cfg)
        jobs = [delayed(run_unit)((f,), ["slow", "benign"], cfg, th, best, hf) for f in fams]
        jobs += [
            delayed(run_unit)((f, fams[(i + 1) % len(fams)]), ["mixed"], cfg, th, best, hf)
            for i, f in enumerate(fams)
        ]
        recs = Parallel(n_jobs=cfg["compute"]["grid_jobs"])(jobs)
        res = pd.DataFrame([r for rs in recs for r in rs]).assign(
            grid="stress", benign_status=prov["status"], benign_source=prov["source"]
        )
        res.to_parquet(res_dir / "stress_results.parquet", index=False)
        n_boot = cfg["model"]["bootstrap_n"]
        slow = res[res["injection_type"] == "slow"]
        fused_vs_lf = evaluate.paired_delay_diff(
            slow, "FUSED", "LF", "family_id", n_boot, cfg["seed"]
        )
        fused_row = th_df[th_df["detector"] == "FUSED"].iloc[0]
        cap = cfg["detect"]["max_false_alarms_per_26w"]
        ben = res[res["injection_type"] == "benign"].groupby("detector")["detected"].mean()
        checks = {
            "fused_faster_on_slow": bool(fused_vs_lf["mean"] > 0 and fused_vs_lf["ci_lo"] > 0),
            "fused_within_cap_on_check_seeds": bool(fused_row["null_alarms_per_26w_check"] <= cap),
            "fused_no_more_alarms_than_lf_on_benign_shift": bool(
                ben.get("FUSED", np.nan) <= ben.get("LF", np.nan)
            ),
        }
        cov = {
            name: canary.coverage_check(
                20_000,
                prev,
                int(cfg["canary"]["n_per_week"] * cfg["canary"]["stratified_share"]),
                cfg["canary"],
                200,
                cfg["seed"],
            )
            for name, prev in (("realistic", 1 / 101), ("dev", 1 / 6))
        }
        summary = (
            res.groupby(["injection_type", "detector"])
            .agg(
                power=("detected", "mean"),
                censored_delay=("censored_delay", "mean"),
                pre_onset_alarms=("pre_onset_alarms", "mean"),
            )
            .reset_index()
        )
        facts = {
            "provenance": prov,
            "best_baseline": best,
            "families": fams,
            "fused_vs_lf_slow": fused_vs_lf,
            "fused_null_check_rate": float(fused_row["null_alarms_per_26w_check"]),
            "benign_alarm_rate": ben.to_dict(),
            "checks": checks,
            "h3_supported": all(checks.values()),
            "canary_coverage": cov,
        }
        (res_dir / "hypothesis_h3.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        out = repo_path("reports")
        (out / "stress.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "stress.md").write_text(render(facts, summary))
        log.info("H3 supported=%s %s", facts["h3_supported"], checks)


def render(f: dict, summary: pd.DataFrame) -> str:
    p, fv = f["provenance"], f["fused_vs_lf_slow"]
    verdict = "**supported**" if f["h3_supported"] else "**not supported**"
    cov = pd.DataFrame(f["canary_coverage"]).T.reset_index(names="mode")[
        ["mode", "prevalence", "n", "truth", "mean_estimate", "coverage"]
    ]
    return "\n".join(
        [
            "# Step 11: canary, FUSED tier, stress grid (H3)",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
            f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            f"## H3: canary labels add detection beyond LF on slow drift: {verdict}",
            "",
            f"- FUSED vs LF on slow drift: LF minus FUSED censored delay {fv['mean']:.2f} weeks "
            f"(95% CI {fv['ci_lo']:.2f} to {fv['ci_hi']:.2f}, {fv['n_pairs']} pairs).",
            "- FUSED false alarms on the null check seeds: "
            f"{f['fused_null_check_rate']:.2f} per 26 weeks.",
            f"- Benign shift, share of runs with an alarm: {f['benign_alarm_rate']}.",
            f"- Checks: {f['checks']}.",
            "",
            f"Families {f['families']}; best core baseline: `{f['best_baseline']}`.",
            "",
            markdown_table(summary, digits=3),
            "## Canary recall estimate: coverage check (step 11 acceptance)",
            "",
            "Share of 200 synthetic samples whose 95% CI covers the true recall, with the design's "
            "50 stratified labels per week. The estimate is unbiased, but the interval "
            "undercovers: "
            "with so few labels, missed phishing below the threshold is rarely sampled. The design "
            "asks for at least 90%; this is not met, and the stratified estimate is monitoring "
            "only (H3 uses the blind-spot rate C1).",
            "",
            markdown_table(cov, digits=3),
        ]
    )


if __name__ == "__main__":
    main()
