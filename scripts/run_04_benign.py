"""Benign pool summary, projected reuse, and static-set label checks (design step 4).

Uses the configured `benign.source` and records its provenance; while the panel is still
downloading the numbers are provisional. Writes reports/benign_pool.{md,json} (counts only) and
data/interim/static/{huggingface,uci}.parquet (1 = phishing).
"""

import json

import pandas as pd

from src import benign, static_sets
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table

log = get_logger("run_04")


def pool_tables(pool: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """URLs per crawl, per rank bucket and per domain group."""
    by_crawl = (
        pool.groupby(["crawl_id", "crawl_midpoint"])
        .agg(urls=("url", "size"), domains=("domain", "nunique"))
        .reset_index()
        .sort_values("crawl_midpoint")
    )
    by_crawl["crawl_midpoint"] = by_crawl["crawl_midpoint"].dt.date.astype(str)
    by_bucket = pool.groupby("bucket").agg(urls=("url", "size"), domains=("domain", "nunique"))
    by_group = pool.groupby("benign_group").agg(urls=("url", "size"), domains=("domain", "nunique"))
    return {
        "crawl": by_crawl,
        "bucket": by_bucket.reset_index(),
        "group": by_group.reset_index(),
    }


def static_checks(cfg: dict) -> list[dict]:
    """Decide each static set's phishing label from the data and save it as 1 = phishing."""
    tranco = benign.tranco_for_date(cfg["benign"]["panel_tranco_date"], cfg)
    top = cfg["verify"]["label_check_top"]
    platforms = set(
        static_sets.registered_domains(pd.Series(["http://" + h for h in cfg["shared_hosts"]]))
    )
    op = pd.read_parquet(
        repo_path(cfg["paths"]["interim"]) / "phish" / "openphish.parquet", columns=["url"]
    )
    known = set(static_sets.registered_domains(op["url"])) - platforms
    out = []
    for name in static_sets.SETS:
        raw = static_sets.load_static_set(name, cfg)
        check = static_sets.label_check(raw, tranco, top, known, platforms)
        phish = static_sets.phishing_value(check)
        norm = static_sets.normalise(raw, phish)
        static_sets.save_static_set(name, norm, cfg)
        out.append(
            {
                "set": name,
                "rows": int(len(raw)),
                "without_scheme": int((~raw["had_scheme"]).sum()),
                "check": check.to_dict("records"),
                "phishing_value": phish.item() if hasattr(phish, "item") else phish,
                "kept": int(len(norm)),
                "phishing_kept": int(norm["label"].sum()),
            }
        )
    return out


def render(f: dict, tables: dict[str, pd.DataFrame], reuse: pd.DataFrame) -> str:
    p = f["provenance"]
    lines = [
        "# Step 4: benign pool and static-set labels",
        "",
        f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
        f"{p['n_crawls_window']} crawls; planned crawls still missing: "
        f"{len(p['planned_missing'])}). Provisional numbers are not findings.",
        "",
        "## Pool",
        "",
        markdown_table(tables["crawl"]),
        markdown_table(tables["bucket"]),
        markdown_table(tables["group"]),
        "## Projected reuse (cap " + f"{f['max_reuse']})",
        "",
        markdown_table(reuse, digits=2),
        "Reuse = benign draws / distinct eval-group URLs available (design 2.4). "
        "The measured values come with the streams in step 5.",
        "",
        "## Static sets (sensitivity only): label meaning decided from the data",
        "",
        "Phishing = the label whose URLs most often sit on known phishing domains (registered "
        "domains seen in OpenPhish, excluding shared-hosting platforms). Tranco shares are shown "
        "as support; they alone mislead, because phishing on popular platforms looks legitimate.",
        "",
    ]
    for s in f["static"]:
        shares = ", ".join(
            f"label {c['label_raw']}: {c['rows']:,} rows, {c['known_phish_share']:.1%} on known "
            f"phishing domains, {c['tranco_share']:.1%} in Tranco, {c['top_share']:.1%} in its "
            f"top {f['top']:,}, {c['on_platform']:.1%} on hosting platforms"
            for c in s["check"]
        )
        lines.append(
            f"- **{s['set']}**: {s['rows']:,} rows ({s['without_scheme']:,} without a scheme). "
            f"{shares}. Phishing = **{s['phishing_value']}**; stored as 1 = phishing: "
            f"{s['kept']:,} unique URLs, {s['phishing_kept']:,} phishing."
        )
    lines += [
        "",
        "The UCI page states both conventions (its current text says 1 = legitimate, its edit "
        "history says the opposite); the data agrees with the current text. The HuggingFace card "
        "has no description.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Summarise the configured benign pool, project reuse, check static-set labels."""
    cfg = load_config()
    with track("04_benign", repo_path(cfg["paths"]["runtime"])):
        pool = benign.load_benign_pool(cfg)
        prov = benign.benign_provenance(pool, cfg)
        tables = pool_tables(pool)
        reuse = benign.reuse_projection(pool, cfg)
        facts = {
            "provenance": prov,
            "max_reuse": cfg["benign"]["max_reuse"],
            "top": cfg["verify"]["label_check_top"],
            "reuse": reuse.to_dict("records"),
            "static": static_checks(cfg),
            "tables": {k: v.to_dict("records") for k, v in tables.items()},
        }
        out = repo_path("reports")
        (out / "benign_pool.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "benign_pool.md").write_text(render(facts, tables, reuse))
        over = reuse[reuse["reuse"] > cfg["benign"]["max_reuse"]]
        if prov["status"] == "final" and not over.empty:
            raise SystemExit(
                f"final pool: reuse above max_reuse for {over.to_dict('records')}: stop and ask"
            )
        log.info("wrote reports/benign_pool.md (%s)", prov["status"])


if __name__ == "__main__":
    main()
