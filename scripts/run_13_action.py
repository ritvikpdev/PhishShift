"""Labeling budget, analyst noise and retraining policies: H4 part 2 (design step 13, 4.7).

    python -m scripts.run_13_action --cost   # one unit of each kind, projected wall time
    python -m scripts.run_13_action          # every run (refuses if the projection is too long)

Injection runs (stationary, realistic logreg): for each picked family and seed, step injection at
`action.main.rate`; labels are chosen `select_after_onset` weeks after onset by every strategy,
arrive `budget_label_weeks` later, and the retrain uses the supply of the last `retrain_weeks`
labeled weeks + canary labels + budget labels (theme matches weighted). Sensitivity (first
`sensitivity.n_families` families): budgets, analyst flip rate, label delay. Chronological: the
same at every step 9 LF alarm, and the retraining policies. H4 (part 2): novelty or pattern beats
both random and uncertainty at the main budget (paired family-cluster bootstrap CI above 0).
Writes data/processed/results/{budget_results,policy_results}.parquet, reports/action.{md,json}.
"""

import argparse
import json
import sys
import time
from dataclasses import replace

import duckdb
import pandas as pd
from joblib import Parallel, delayed

from src import benign, canary, evaluate, experiment, features, inject, models, policy, radar
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.streams import (
    build_chronological_run,
    build_stationary_run,
    drop_labels,
    stationary_benign,
)

log = get_logger("run_13")
MODE, KIND = "realistic", "logreg"
DONOR_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.campaign_key, f.domain_key
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_campaign c USING (campaign_key)
WHERE f.label = 1 AND c.family_id = ?
ORDER BY f.url_key
"""
COLS = policy.TRAIN_COLS


def settings(cfg: dict, sensitivity: bool) -> list[dict]:
    """Main settings (every strategy at the main budget, no noise, the study label delay) plus,
    for sensitivity families, other budgets, the analyst flip rate and other label delays."""
    a = cfg["action"]
    main, sens = a["main"], a["sensitivity"]
    delay = cfg["study"]["label_delay_weeks"]
    base = {"budget": main["budget"], "flip_rate": main["flip_rate"], "delay_weeks": delay}
    out = [{"strategy": s, **base, "grid": "main"} for s in a["strategies"]]
    if sensitivity:
        for s in a["strategies"]:
            out += [{"strategy": s, **base, "budget": b, "grid": "budget"} for b in sens["budgets"]]
            out += [
                {"strategy": s, **base, "flip_rate": f, "grid": "flip"} for f in sens["flip_rates"]
            ]
            out += [
                {"strategy": s, **base, "delay_weeks": d, "grid": "delay"}
                for d in sens["label_delays"]
            ]
    return out


def theme_keys(rows: pd.DataFrame, sig: pd.DataFrame, args: tuple) -> set:
    """url_keys of `rows` that match a significant pattern of an active theme."""
    if sig.empty or rows.empty:
        return set()
    uniq = rows[["url_key", "url"]].drop_duplicates("url_key").reset_index(drop=True)
    hit = policy.theme_match(features.transactions(uniq, *args), sig["itemsets"])
    return set(uniq.loc[hit, "url_key"])


def with_cache(df: pd.DataFrame, cache: radar.UrlCache) -> pd.DataFrame:
    rows, _, _ = cache.take(drop_labels(df))
    return df.reset_index(drop=True).assign(
        score=rows["score"].to_numpy(), novelty=rows["novelty"].to_numpy()
    )


def window_rows(world: policy.World, select_t: int, sets: list[dict], cfg: dict) -> pd.DataFrame:
    """Every row any retrain of this selection week could train on (for theme matching)."""
    a = cfg["action"]
    arrive = select_t + a["budget_label_weeks"]
    lo = arrive - max(s["delay_weeks"] for s in sets) - a["retrain_weeks"] + 1
    sup = world.supply[world.supply["t"].between(lo, arrive)]
    can = world.canary[world.canary["t"].between(arrive - a["retrain_weeks"], arrive)]
    cand = world.stream[world.stream["t"] == select_t]
    return pd.concat([sup[COLS], can[COLS], cand[COLS]], ignore_index=True)


def stationary_unit(fam: int, seeds: list[int], sets: list[dict], cfg: dict) -> list[dict]:
    """One retrain-free setup per family; per seed: inject, theme, then every setting."""
    a, inj = cfg["action"], cfg["inject"]
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    setup = experiment.prepare(con, cfg, MODE, KIND, cfg["seed"], (fam,))
    donors = con.execute(DONOR_SQL, [int(fam)]).df()
    if len(donors) < inj["min_family_size"]:
        raise RuntimeError(f"family {fam} has {len(donors)} donors: run `make families`")
    runs = {
        s: experiment.later_weeks(
            build_stationary_run(con, MODE, cfg, cfg["seed"], s, (fam,))["monitored"], setup
        )
        for s in seeds
    }
    cache = radar.UrlCache.build(setup.ref, pd.concat([*runs.values(), donors], ignore_index=True))
    ctx = experiment.slice_context(setup, cfg)
    onset = setup.n_train + setup.n_ref + inj["onset_monitor_week"]
    sel = onset + a["select_after_onset"]
    arrive = sel + a["budget_label_weeks"]
    delays = [s["delay_weeks"] for s in sets]
    sup_weeks = list(
        range(
            max(setup.n_train + 1, arrive - max(delays) - a["retrain_weeks"] + 1),
            arrive - min(delays) + 1,
        )
    )
    records = []
    for s in seeds:  # loop over seeds
        injected = inject.inject(
            runs[s], donors, a["main"]["type"], a["main"]["rate"], onset, cfg, s * 1000 + 900
        )
        _, themes, sig, _ = experiment.alarm_themes(setup, cache, injected, sel, ctx, cfg)
        stream = with_cache(injected, cache).assign(t=lambda d: d["synthetic_week"])
        supply = pd.concat(
            [
                setup.training[COLS + ["synthetic_week"]],
                injected.loc[injected["label"] == 1, COLS + ["synthetic_week"]],
                stationary_benign(con, MODE, cfg, s + 500, sup_weeks)[COLS + ["synthetic_week"]],
            ],
            ignore_index=True,
        ).assign(t=lambda d: d["synthetic_week"])
        recent = stream[stream["t"].between(sel - a["retrain_weeks"], sel)]
        can = canary.canary_labels(
            recent, recent["score"], recent["novelty"], setup.ref, cfg["canary"], s, "t"
        )
        world = policy.World(setup.model, KIND, stream, supply, can)
        world.theme_keys = theme_keys(window_rows(world, sel, sets, cfg), sig, ctx["args"])
        res = policy.budget_experiment(world, sel, sets, cfg, s)
        records += res.assign(
            background="stationary",
            family_id=int(fam),
            alarm_week=int(sel),
            themes=int(len(themes)),
            theme_rows=int(len(world.theme_keys)),
        ).to_dict("records")
        log.info("family %s seed %s: %d settings", fam, s, len(res))
    con.close()
    return records


def chrono_world(cfg: dict, con) -> tuple[experiment.Setup, radar.UrlCache, policy.World, dict]:
    """The chronological realistic logreg run of steps 6, 8 and 9 as a World (training supply for
    every week: the training view, train-group benign)."""
    lay = cfg["layout"]
    root = repo_path(cfg["paths"]["processed"]) / "streams" / "chronological" / MODE
    load = lambda v: pd.read_parquet(root / v).assign(  # noqa: E731
        week_key=lambda d: d["week_key"].astype("int64")
    )
    train, mon = load("training"), load("monitored")
    weeks = sorted(mon["week_key"].unique())
    pos = {w: i for i, w in enumerate(weeks)}
    model = models.train(train, KIND, cfg, cfg["seed"])
    rules = radar.fit_rules(train, cfg)
    anchor = drop_labels(mon[mon["week_key"].isin(weeks[: lay["train_weeks"]])]).reset_index(
        drop=True
    )
    ref = radar.Reference.fit(anchor, model, rules, cfg, MODE)
    setup = experiment.Setup(
        MODE,
        KIND,
        model,
        ref,
        anchor,
        radar.encode(ref, anchor["url"]),
        lay["train_weeks"],
        lay["ref_weeks"],
        train,
    )
    later = mon[mon["week_key"].isin(weeks[lay["train_weeks"] :])].reset_index(drop=True)
    cache = radar.UrlCache.build(ref, later)
    stream = with_cache(later, cache).assign(t=lambda d: d["week_key"].map(pos))
    n_phish = cfg["modes"][MODE]["chronological_phish_per_week"]
    supply = build_chronological_run(
        con, MODE, cfg, cfg["seed"], weeks, "training", phish_per_week=n_phish
    ).assign(t=lambda d: d["week_key"].map(pos))
    can = canary.canary_labels(
        stream, stream["score"], stream["novelty"], ref, cfg["canary"], cfg["seed"], "t"
    )
    log.info(
        "chronological world: %d monitored rows, %d supply rows, %d canary labels",
        len(stream),
        len(supply),
        len(can),
    )
    return setup, cache, policy.World(model, KIND, stream, supply, can), pos


def lf_alarm_weeks(cfg: dict) -> list[int]:
    alarms = pd.read_parquet(repo_path(cfg["paths"]["results"]) / "real_drift_alarms.parquet")
    return [int(w) for w in alarms.loc[alarms["LF"], "week_key"]]


def theme_records(now: pd.DataFrame, themes: pd.DataFrame, n_sig: int, week_key: int, t: float):
    """Themes at a real alarm, items only (no URLs): size, share of the slice URLs, and from the
    true labels (evaluation only) the phishing share and the missed-phishing share."""
    y = now["label"].to_numpy()
    missed = (y == 1) & (now["score"].to_numpy() <= t)
    return [
        {
            "alarm_week": int(week_key),
            "theme_rank": int(r.theme_id) + 1,
            "items": " & ".join(r.items),
            "n_urls": int(len(r.rows)),
            "share_of_slice": float(r.share),
            "phish_share": float(y[r.rows].mean()) if len(r.rows) else float("nan"),
            "missed_phish_share": float(missed[r.rows].mean()) if len(r.rows) else float("nan"),
            "significant_patterns": int(n_sig),
            "slice_urls": int(len(now)),
        }
        for r in themes.itertuples()
    ]


def chrono_alarm(setup, cache, world, pos, week_key, sets, cfg) -> tuple[list[dict], list[dict]]:
    """Budget runs at one real LF alarm; also the alarm's themes (items only)."""
    ctx = experiment.slice_context(setup, cfg)
    now, themes, sig, _ = experiment.alarm_themes(
        setup, cache, world.stream.drop(columns="t"), week_key, ctx, cfg
    )
    found = theme_records(now, themes, len(sig), week_key, setup.model.threshold)
    t = pos[week_key]
    w = replace(world, theme_keys=theme_keys(window_rows(world, t, sets, cfg), sig, ctx["args"]))
    out = []
    for s in cfg["action"]["seeds"]:  # loop over seeds
        out += (
            policy.budget_experiment(w, t, sets, cfg, s)
            .assign(
                background="chronological",
                family_id=-1,
                alarm_week=int(week_key),
                themes=int(len(themes)),
                theme_rows=int(len(w.theme_keys)),
            )
            .to_dict("records")
        )
    log.info("chronological alarm %s: %d themes", week_key, len(themes))
    return out, found


def _alarm_batch(setup, cache, world, pos, weeks, sets, cfg) -> list[tuple]:
    return [(wk, chrono_alarm(setup, cache, world, pos, wk, sets, cfg)) for wk in weeks]


def chrono_alarms(setup, cache, world, pos, weeks, sets, cfg) -> list[tuple[list, list]]:
    """`chrono_alarm` for every alarm week, in `compute.alarm_jobs` worker processes (one batch
    each, so the shared objects are copied once per worker); results in `weeks` order."""
    n = max(1, min(cfg["compute"]["alarm_jobs"], len(weeks)))
    batches = [weeks[i::n] for i in range(n)]
    parts = Parallel(n_jobs=n)(
        delayed(_alarm_batch)(setup, cache, world, pos, b, sets, cfg) for b in batches if b
    )
    done = dict(r for part in parts for r in part)
    return [done[wk] for wk in weeks]


def policies(world: policy.World, alarm_ts: list[int], cfg: dict) -> pd.DataFrame:
    lay, a = cfg["layout"], cfg["action"]
    first = lay["ref_weeks"]  # stream starts after the training weeks; monitoring after reference
    weeks = sorted(t for t in world.stream["t"].unique() if t >= lay["train_weeks"] + first)
    jobs = [
        delayed(policy.run_policy)(
            world,
            name,
            policy.policy_schedule(name, weeks, alarm_ts, a["policy"]["every_weeks"]),
            weeks,
            cfg,
            cfg["seed"],
        )
        for name in policy.POLICIES
    ]
    return pd.concat(Parallel(n_jobs=cfg["compute"]["grid_jobs"])(jobs), ignore_index=True)


def cost(cfg: dict) -> dict:
    """Time one injection unit (main settings, one seed), one sensitivity unit and one
    chronological alarm; project the full run's wall time."""
    a = cfg["action"]
    fams = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"][
        "picked"
    ]
    seed = a["seeds"][:1]
    t0 = time.perf_counter()
    stationary_unit(fams[0], seed, settings(cfg, False), cfg)
    t_main = time.perf_counter() - t0
    t0 = time.perf_counter()
    stationary_unit(fams[0], seed, settings(cfg, True), cfg)
    t_sens = time.perf_counter() - t0
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    t0 = time.perf_counter()
    setup, cache, world, pos = chrono_world(cfg, con)
    t_world = time.perf_counter() - t0
    alarms = lf_alarm_weeks(cfg)
    t0 = time.perf_counter()
    if alarms:
        chrono_alarm(setup, cache, world, pos, alarms[0], settings(cfg, False), cfg)
    t_alarm = time.perf_counter() - t0
    con.close()
    jobs = cfg["compute"]["grid_jobs"]
    n_main, n_sens = a["main"]["n_families"], a["sensitivity"]["n_families"]
    n_seeds = len(a["seeds"])
    # per (family, seed): setup costs repeat per family, so the per-seed estimate is conservative
    stationary = ((n_main - n_sens) * t_main + n_sens * t_sens) * n_seeds / jobs
    n_weeks = int(world.stream["t"].nunique()) - cfg["layout"]["ref_weeks"]
    t_retrain = t_alarm / max(len(a["seeds"]) * (len(a["strategies"]) + 2), 1)
    policy_retrains = n_weeks + n_weeks / a["policy"]["every_weeks"] + len(alarms)
    alarm_jobs = max(1, min(cfg["compute"]["alarm_jobs"], len(alarms)))
    chrono = (
        t_world + t_alarm * -(-len(alarms) // alarm_jobs) + policy_retrains * t_retrain / jobs * 2
    )
    out = {
        "unit_main_s": t_main,
        "unit_sensitivity_s": t_sens,
        "chrono_world_s": t_world,
        "chrono_alarm_s": t_alarm,
        "lf_alarms": len(alarms),
        "projected_hours": (stationary + chrono) / 3600,
        "max_projected_hours": a["max_projected_hours"],
    }
    log.info("cost check: %s", {k: round(v, 2) for k, v in out.items()})
    return out


def h4_budget(res: pd.DataFrame, cfg: dict, view: str = "") -> tuple[pd.DataFrame, bool]:
    """Targeted (novelty, pattern) minus random and uncertainty on recall recovered at the main
    budget, injection runs, paired by (family, seed), family-cluster bootstrap. `view` "_1fpr"
    uses recall at a matched 1% FPR (reported alongside; the design's test is the default)."""
    main = res[(res["background"] == "stationary") & (res["grid"] == "main")]
    main = main[main[f"recovery_defined{view}"]]
    rows = []
    for t in ("novelty", "pattern"):
        for b in ("random", "uncertainty"):
            r = evaluate.paired_diff(
                main,
                f"recall_recovered{view}",
                "strategy",
                b,
                t,
                ["family_id", "seed"],
                "family_id",
                cfg["model"]["bootstrap_n"],
                cfg["seed"],
            )
            rows.append({"targeted": t, "versus": b, **r})
    out = pd.DataFrame(rows)
    beats = out.assign(ok=out["ci_lo"] > 0).groupby("targeted")["ok"].all()
    return out, bool(beats.any())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cost", action="store_true", help="time one unit and project the run")
    args = parser.parse_args()
    cfg = load_config()
    a = cfg["action"]
    res_dir, out = repo_path(cfg["paths"]["results"]), repo_path("reports")
    cost_path = out / "action_cost.json"
    if args.cost:
        with track("13_action_cost", repo_path(cfg["paths"]["runtime"])):
            c = cost(cfg)
        cost_path.write_text(json.dumps(c, indent=2) + "\n")
        return
    if not cost_path.exists():
        sys.exit("Run the cost check first: python -m scripts.run_13_action --cost")
    c = json.loads(cost_path.read_text())
    if c["projected_hours"] > a["max_projected_hours"]:
        sys.exit(
            f"Projected {c['projected_hours']:.1f} h exceeds action.max_projected_hours "
            f"({a['max_projected_hours']}): stop and ask (design 4.7)."
        )
    with track("13_action", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        fams = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"][
            "picked"
        ][: a["main"]["n_families"]]
        n_sens = a["sensitivity"]["n_families"]
        jobs = [
            delayed(stationary_unit)(f, a["seeds"], settings(cfg, i < n_sens), cfg)
            for i, f in enumerate(fams)
        ]
        recs = Parallel(n_jobs=cfg["compute"]["grid_jobs"])(jobs)
        con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
        setup, cache, world, pos = chrono_world(cfg, con)
        con.close()
        alarms = lf_alarm_weeks(cfg)
        found = []
        for r, th in chrono_alarms(setup, cache, world, pos, alarms, settings(cfg, False), cfg):
            recs.append(r)
            found += th
        pd.DataFrame(found).assign(benign_status=prov["status"]).to_parquet(
            res_dir / "real_alarm_themes.parquet", index=False
        )  # items only, no URLs
        res = pd.DataFrame([r for rs in recs for r in rs]).assign(
            run_id="budget", mode=MODE, benign_status=prov["status"]
        )
        res.to_parquet(res_dir / "budget_results.parquet", index=False)
        pol = policies(world, [pos[w] for w in alarms], cfg)
        week_of = {t: w for w, t in pos.items()}
        pol = pol.assign(
            week_key=pol["t"].map(week_of),
            run_id="policy",
            background="chronological",
            mode=MODE,
            model=KIND,
            benign_status=prov["status"],
        )
        pol.to_parquet(res_dir / "policy_results.parquet", index=False)
        h4t, supported = h4_budget(res, cfg)
        h4m, supported_m = h4_budget(res, cfg, "_1fpr")
        facts = summarise(res, pol, h4t, supported, prov, c)
        facts |= {
            "h4_budget_matched_fpr": h4m.to_dict("records"),
            "h4_budget_matched_fpr_supported": supported_m,
        }
        (res_dir / "hypothesis_h4_budget.json").write_text(
            json.dumps(facts, indent=2, default=str) + "\n"
        )
        (out / "action.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "action.md").write_text(render(facts, res, pol, h4t, h4m))
        log.info("H4 budget supported=%s; undefined recovery %s", supported, facts["undefined"])


def summarise(res, pol, h4t, supported, prov, c) -> dict:
    def count(col: str) -> dict:
        n = res.groupby(["background", "grid"])[col].agg(lambda s: int((~s).sum())).to_dict()
        return {f"{b} {g}": v for (b, g), v in n.items()}

    return {
        "provenance": prov,
        "h4_budget_supported": supported,
        "h4_budget": h4t.to_dict("records"),
        "runs": int(len(res)),
        "undefined": count("recovery_defined"),
        "undefined_matched_fpr": count("recovery_defined_1fpr"),
        "policies": policy_table(pol).to_dict("records"),
        "cost": c,
    }


def policy_table(pol: pd.DataFrame) -> pd.DataFrame:
    last = pol.sort_values("t").groupby("policy").tail(1).set_index("policy")
    agg = pol.groupby("policy").agg(
        recall_mean=("recall_fixed", "mean"),
        recall_min=("recall_fixed", "min"),
        fpr_mean=("fpr_fixed", "mean"),
        recall_at_1fpr_mean=("recall_at_1fpr", "mean"),
        benign_per_week=("n_benign", "median"),
    )
    agg["retrains"] = last["retrains"]
    agg["labels_budget"] = last["labels_budget"]
    agg["labels_canary"] = last["labels_canary"]
    return agg.reindex([p for p in policy.POLICIES if p in agg.index]).reset_index()


def render(
    f: dict, res: pd.DataFrame, pol: pd.DataFrame, h4t: pd.DataFrame, h4m: pd.DataFrame
) -> str:
    p = f["provenance"]
    verdict = "**supported**" if f["h4_budget_supported"] else "**not supported**"
    verdict_m = "supported" if f["h4_budget_matched_fpr_supported"] else "not supported"
    keys = ["background", "grid", "strategy", "budget", "flip_rate", "delay_weeks"]
    cols = ["recall_recovered", "recall_policy", "injected_recall_policy", "phish_labeled"]
    by = res[res["recovery_defined"]].groupby(keys)[cols].mean().reset_index()
    cols_m = ["recall_recovered_1fpr", "recall_1fpr_policy"]
    by_m = res[res["recovery_defined_1fpr"]].groupby(keys)[cols_m].mean().reset_index()
    refs = ["recall_none", "recall_supply", "recall_oracle"]
    refs += [f"recall_1fpr_{k}" for k in ("none", "supply", "oracle")]
    ref = res.groupby(["background", "grid", "delay_weeks"])[refs].mean().reset_index()
    return "\n".join(
        [
            "# Step 13: labeling budget, analyst noise, retraining policies (H4, part 2)",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
            f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            "Recall recovered = (R_policy - R_no_retrain) / (R_oracle - R_no_retrain) over the 4 "
            "weeks after the labels arrive; runs whose oracle gap is under the minimum are "
            "undefined and excluded.",
            "",
            f"## H4 (part 2): targeted labels beat random and uncertainty: {verdict}",
            "",
            "Paired difference in recall recovered (targeted minus other), injection runs at the "
            "main budget, 95% CI by resampling families:",
            "",
            markdown_table(h4t, digits=3),
            f"Runs: {f['runs']}. Undefined recovery (excluded): {f['undefined']}.",
            "",
            "## Recall recovered by setting",
            "",
            markdown_table(by, digits=3),
            "## Alongside: recall at a matched 1% FPR",
            "",
            "Each retrain also changes the false-alarm rate (it sees eval-domain benign through "
            "the canary), so recall at each model's own threshold compares models at different "
            "FPRs. Here every model's threshold is set on the same evaluation benign rows at 1% "
            "FPR (rows unseen by every model; benign domains unseen by every non-oracle model, so "
            "the oracle is an upper bound and recovery against it is conservative). Not the "
            f"design's H4 test; on this view H4 would be {verdict_m}.",
            "",
            markdown_table(h4m, digits=3),
            f"Undefined recovery on this view: {f['undefined_matched_fpr']}. It needs at least "
            "100 evaluation benign rows; median per run: "
            f"{res.groupby('background')['eval_benign'].median().to_dict()}.",
            "",
            markdown_table(by_m, digits=3),
            "## Reference recalls",
            "",
            "No retrain; retrain on supply and canary labels only; oracle. Own threshold, then "
            "matched 1% FPR:",
            "",
            markdown_table(ref, digits=3),
            "## Retraining policies (chronological realistic logreg)",
            "",
            "Each retrain buys the policy budget of labels and uses the last 8 labeled weeks plus "
            "canary labels; alarm-triggered retrains happen at the step 9 LF alarms. FPR and "
            "recall at 1% FPR use benign rows from domains the model in force never trained on; "
            "`benign_per_week` is how many there were (median), so check it before reading FPR.",
            "",
            markdown_table(pd.DataFrame(f["policies"]), digits=3),
            f"Cost check: projected {f['cost']['projected_hours']:.1f} h "
            f"(limit {f['cost']['max_projected_hours']} h).",
        ]
    )


if __name__ == "__main__":
    main()
