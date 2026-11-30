"""Warehouse, both backgrounds and modes, shortcut audit (design step 5).

Loads the star schema into data/processed/phishshift.duckdb, builds every chronological week for
both modes and views and one stationary run per mode (data/processed/streams/), checks that no
campaign or benign domain is in both training and evaluation, measures benign reuse, and runs the
shortcut audit. Writes reports/warehouse_streams.{md,json}; numbers carry the benign provenance.
"""

import json
import shutil

import duckdb
import pandas as pd

from src import audit, benign, streams, warehouse
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.url_parser import canonicalize

log = get_logger("run_05")


def load_warehouse(cfg: dict) -> tuple[duckdb.DuckDBPyConnection, dict]:
    """Rebuild the DuckDB file from the step 3 timeline and the configured benign pool."""
    phish = pd.read_parquet(repo_path(cfg["paths"]["interim"]) / "phish" / "openphish.parquet")
    phish = phish.assign(source_name="OpenPhish")
    fam_path = repo_path(cfg["paths"]["interim"]) / "phish" / "families.parquet"
    if fam_path.exists():  # step 7 output: keep family ids across warehouse rebuilds
        fam = pd.read_parquet(fam_path, columns=["url", "family_id"])
        phish = phish.merge(fam, on="url", how="left")
    pool = benign.load_benign_pool(cfg)
    prov = benign.benign_provenance(pool, cfg)
    pool = pool.assign(url=pool["url"].map(canonicalize), source_name="CommonCrawl")
    pool = pool.dropna(subset=["url"])
    path = repo_path(cfg["paths"]["duckdb"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    con = duckdb.connect(str(path))
    warehouse.create_schema(con)
    warehouse.load_star_schema(con, phish, pool, cfg)
    return con, prov


def week_stats(df: pd.DataFrame, week_col: str) -> dict:
    """Phishing and benign per week (min / median / max) and the ratio."""
    g = df.groupby([week_col, "label"]).size().unstack(fill_value=0)
    return {
        "weeks": int(len(g)),
        "phish_min": int(g.get(1, pd.Series([0])).min()),
        "phish_median": float(g.get(1, pd.Series([0])).median()),
        "benign_min": int(g.get(0, pd.Series([0])).min()),
        "benign_median": float(g.get(0, pd.Series([0])).median()),
        "ratio_median": float((g.get(0, 0) / g.get(1, 1).replace(0, 1)).median()),
    }


def leakage(training: pd.DataFrame, evaluation: pd.DataFrame) -> dict:
    """Campaigns and benign domains shared between training rows and evaluation rows."""
    tc = set(training.loc[training["label"] == 1, "campaign_key"])
    ec = set(evaluation.loc[evaluation["label"] == 1, "campaign_key"])
    td = set(training.loc[training["label"] == 0, "domain_key"])
    ed = set(evaluation.loc[evaluation["label"] == 0, "domain_key"])
    return {"shared_campaigns": len(tc & ec), "shared_benign_domains": len(td & ed)}


def save(df: pd.DataFrame, *parts: str, cfg: dict, week_col: str) -> None:
    """Parquet partitioned by week under data/processed/streams/."""
    out = repo_path(cfg["paths"]["processed"]).joinpath("streams", *parts)
    shutil.rmtree(out, ignore_errors=True)
    df.to_parquet(out, partition_cols=[week_col], index=False)


def main() -> None:
    """Build and check every stream; run the shortcut audit."""
    cfg = load_config()
    lay = cfg["layout"]
    with track("05_warehouse", repo_path(cfg["paths"]["runtime"])):
        con, prov = load_warehouse(cfg)
        weeks = list(warehouse.week_keys(con))
        train_w, later_w = weeks[: lay["train_weeks"]], weeks[lay["train_weeks"] :]
        eval_w = weeks[lay["train_weeks"] + lay["ref_weeks"] :]
        runs, checks = {}, {}
        for mode, m in cfg["modes"].items():
            n_phish = m.get("chronological_phish_per_week", m["phish_per_week"])
            mon = streams.build_chronological_run(
                con, mode, cfg, cfg["seed"], weeks, "monitored", phish_per_week=n_phish
            )
            trn = streams.build_chronological_run(
                con, mode, cfg, cfg["seed"], train_w, "training", phish_per_week=n_phish
            )
            save(mon, "chronological", mode, "monitored", cfg=cfg, week_col="week_key")
            save(trn, "chronological", mode, "training", cfg=cfg, week_col="week_key")
            later = mon[mon["week_key"].isin(later_w)]
            runs[f"chronological {mode}"] = {
                **week_stats(mon, "week_key"),
                "phish_per_week_target": n_phish,
                "reuse": streams.reuse_factor(later),
                **leakage(trn, mon[mon["week_key"].isin(eval_w)]),
            }
            st = streams.build_stationary_run(
                con, mode, cfg, cfg["seed"], cfg["detect"]["calib_seeds"][0]
            )
            save(
                st["monitored"], "stationary", mode, "monitored", cfg=cfg, week_col="synthetic_week"
            )
            save(st["training"], "stationary", mode, "training", cfg=cfg, week_col="synthetic_week")
            st_later = st["monitored"][st["monitored"]["synthetic_week"] > lay["train_weeks"]]
            runs[f"stationary {mode}"] = {
                **week_stats(st["monitored"], "synthetic_week"),
                "phish_per_week_target": m["phish_per_week"],
                "reuse": streams.reuse_factor(st_later),
                **leakage(st["training"], st_later),
            }
            if mode == cfg["headline_mode"]:
                test = mon[mon["week_key"].isin(eval_w)]
                checks = {
                    "audit_auc": audit.shortcut_audit(trn, test, cfg),
                    "form_rates": audit.form_rates(test).round(3).to_dict("index"),
                }
        counts = con.execute(
            "SELECT label, count(*) AS n FROM fact_url_observation GROUP BY label ORDER BY label"
        ).df()
        facts = {
            "provenance": prov,
            "warehouse": {int(r.label): int(r.n) for r in counts.itertuples()},
            "runs": runs,
            **checks,
            "audit_range": [cfg["audit"]["auc_min"], cfg["audit"]["auc_max"]],
            "max_reuse": cfg["benign"]["max_reuse"],
        }
        out = repo_path("reports")
        (out / "warehouse_streams.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "warehouse_streams.md").write_text(render(facts))
        con.close()
        log.info(
            "audit AUC %.3f; wrote reports/warehouse_streams.md",
            facts.get("audit_auc", float("nan")),
        )


def render(f: dict) -> str:
    p = f["provenance"]
    runs = pd.DataFrame(f["runs"]).T.reset_index(names="run")
    lo, hi = f["audit_range"]
    rates = pd.DataFrame(f["form_rates"]).T.reset_index(names="class")
    rates["class"] = rates["class"].map(
        {"0": "benign", "1": "phishing", 0: "benign", 1: "phishing"}
    )
    verdict = "within" if lo <= f["audit_auc"] <= hi else "**outside**"
    return "\n".join(
        [
            "# Step 5: warehouse, streams, shortcut audit",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
            f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            f"Warehouse: {f['warehouse'].get(1, 0):,} phishing and {f['warehouse'].get(0, 0):,} "
            "benign observations.",
            "",
            "## Streams",
            "",
            markdown_table(runs, digits=2),
            "Reuse is measured over the reference and monitored weeks (cap "
            f"{f['max_reuse']}). Shared campaigns and benign domains are counted between the "
            "training rows and the evaluation rows; both must be 0.",
            "",
            "## Shortcut audit",
            "",
            f"ROC-AUC of form features alone (https, root path, trailing slash, query), trained on "
            f"the training weeks and tested on the monitored weeks: **{f['audit_auc']:.3f}**, "
            f"{verdict} the accepted range [{lo}, {hi}].",
            "",
            markdown_table(rates, digits=3),
        ]
    )


if __name__ == "__main__":
    main()
