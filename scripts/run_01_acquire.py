"""Acquire every source and test the benign pipeline on a small panel (design step 1).

Writes reports/verification_report.md and reports/verification.json: counts, sizes, timings and
projections only, never URLs. Raw files go to data/raw (logged in data_log.csv); the feasibility
URL samples go to data/interim/feasibility.
"""

import io
import json
import time
import zipfile

import numpy as np
import pandas as pd

from src import benign, net
from src.config import load_config, repo_path
from src.datalog import log_file
from src.gitrepo import clone, commits, path_history
from src.log import get_logger
from src.runtime import track

log = get_logger("run_01")
LINKS_SPECS = [
    ":(glob)phishing-links-NEW-last-hour.txt",
    ":(glob)phishing-links-NEW-last-hour/*.txt",
]
LABEL_HINTS = ("label", "type", "class", "status", "result")
# Report heuristic only (not a pipeline setting): gaps under this count as continuous publishing.
FAST_GAP_H = 1.0


def _data_log(cfg: dict):
    return repo_path(cfg["paths"]["data_log"])


def _write_once(path, payload: dict, source: str, cfg: dict) -> None:
    """Write a JSON manifest into data/raw once (raw files are immutable) and log it."""
    if not path.exists():
        path.write_text(json.dumps(payload, indent=2, default=str) + "\n")
    log_file(path, source, None, _data_log(cfg))


def _span(ts: pd.Series) -> dict:
    return {"n": int(len(ts)), "first": str(ts.min()), "last": str(ts.max())}


def acquire_git(cfg: dict) -> dict:
    """Clone both feeds; facts about commits and the NEW-last-hour link files."""
    raw = benign.raw_dir(cfg, "git")
    start = pd.Timestamp(cfg["study"]["start"], tz="UTC")
    end = pd.Timestamp(cfg["study"]["end"], tz="UTC") + pd.Timedelta(days=1)

    t0 = time.perf_counter()
    op = clone(cfg["sources"]["openphish_repo"], raw / "openphish_public_feed")
    op_sec = time.perf_counter() - t0
    feed = commits(op["dest"], cfg["sources"]["openphish_file"])
    in_window = feed[(feed["committed_at"] >= start) & (feed["committed_at"] < end)]
    gaps_h = feed["committed_at"].diff().dt.total_seconds().div(3600)
    fast = np.flatnonzero(gaps_h.to_numpy() < FAST_GAP_H)
    change_at = (
        feed["committed_at"].iloc[fast[-1] + 1] if len(fast) and fast[-1] + 1 < len(feed) else None
    )
    cadence = {"change_at": str(change_at) if change_at is not None else None}
    if change_at is not None:
        cadence["median_gap_h_before"] = round(
            float(gaps_h[feed["committed_at"] < change_at].median()), 2
        )
        cadence["median_gap_h_after"] = round(
            float(gaps_h[feed["committed_at"] > change_at].median()), 2
        )
    _write_once(raw / "openphish_public_feed.clone.json", op, op["url"], cfg)

    t0 = time.perf_counter()
    pdb = clone(cfg["sources"]["phishdb_repo"], raw / "phishing_database", blobless=True)
    pdb_sec = time.perf_counter() - t0
    hist = path_history(pdb["dest"], LINKS_SPECS)
    hist = hist[~hist["path"].str.endswith(".manifest.txt")]
    hist["layout"] = np.where(hist["path"].str.contains("/"), "folder", "top-level file")
    per_commit = hist.drop_duplicates(["commit", "layout"])
    layouts = {k: _span(g["committed_at"]) for k, g in per_commit.groupby("layout")}
    weeks = per_commit["committed_at"].dt.tz_localize(None).dt.to_period("W-SUN").nunique()
    _write_once(raw / "phishing_database.clone.json", pdb, pdb["url"], cfg)

    return {
        "openphish": {
            "clone_sec": round(op_sec, 1),
            "cloned": op["cloned"],
            "git_mb": round(op["git_bytes"] / 2**20, 1),
            "head": op["head"],
            "feed_commits": _span(feed["committed_at"]),
            "feed_commits_in_window": int(len(in_window)),
            "median_gap_hours": round(float(gaps_h.median()), 2),
            "cadence": cadence,
        },
        "phishing_database": {
            "clone_sec": round(pdb_sec, 1),
            "cloned": pdb["cloned"],
            "git_mb": round(pdb["git_bytes"] / 2**20, 1),
            "n_commits": pdb["n_commits"],
            "head": pdb["head"],
            "links_layouts": layouts,
            "links_files": sorted(hist["path"].unique()),
            "weeks_with_link_commits": int(weeks),
        },
    }


def _table_summary(df: pd.DataFrame) -> dict:
    """Rows, columns and value counts of label-like columns (no URL content)."""
    labels = {
        c: {str(k): int(v) for k, v in df[c].value_counts().items()}
        for c in df.columns
        if any(h in c.lower() for h in LABEL_HINTS) and df[c].nunique() <= 10
    }
    return {"rows": int(len(df)), "columns": list(map(str, df.columns)), "label_counts": labels}


def acquire_files(cfg: dict) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    """collinfo, Tranco, HuggingFace, UCI. Returns facts, crawls in window, Tranco panel list."""
    dlog = _data_log(cfg)
    collinfo = benign.load_collinfo(cfg)
    crawls = benign.crawls_in_window(collinfo, cfg["study"]["start"], cfg["study"]["end"])

    tranco = benign.tranco_for_date(cfg["benign"]["panel_tranco_date"], cfg)
    end_api = cfg["sources"]["tranco_date_api"].format(
        yyyymmdd=cfg["study"]["end"].strftime("%Y%m%d")
    )
    end_meta = json.loads(net.fetch(end_api, cfg, cache=benign.http_cache(cfg)))

    hf_url = cfg["sources"]["hf_benign_csv"]
    hf = net.download_file(
        hf_url, benign.raw_dir(cfg, "huggingface", "PhishBenignDataset.csv"), cfg
    )
    hf_df = pd.read_csv(hf, low_memory=False)
    log_file(hf, hf_url, len(hf_df), dlog)

    uci_url = cfg["sources"]["uci_zip"]
    uci = net.download_file(uci_url, benign.raw_dir(cfg, "uci", "phiusiil_dataset_967.zip"), cfg)
    with zipfile.ZipFile(uci) as z:
        members = z.namelist()
        csv_name = next(m for m in members if m.lower().endswith(".csv"))
        uci_df = pd.read_csv(io.BytesIO(z.read(csv_name)), low_memory=False)
    log_file(uci, uci_url, len(uci_df), dlog)

    facts = {
        "collinfo_crawls_total": len(collinfo),
        "crawls": [
            {
                "crawl_id": r.crawl_id,
                "midpoint": str(r.midpoint.date()),
                "in_window": bool(r.in_window),
            }
            for r in crawls.itertuples()
        ],
        "tranco_panel_list": {"date": str(cfg["benign"]["panel_tranco_date"]), "rows": len(tranco)},
        "tranco_end_list": {k: end_meta.get(k) for k in ("list_id", "available", "created_on")},
        "huggingface": {"mb": round(hf.stat().st_size / 2**20, 1), **_table_summary(hf_df)},
        "uci": {
            "mb": round(uci.stat().st_size / 2**20, 1),
            "members": members,
            **_table_summary(uci_df),
        },
    }
    return facts, crawls, tranco


def _crawl_run(crawl: str, panel: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    """Fetch one crawl's index and the panel's URLs; timing is saved on the first (uncached) run."""
    out_dir = repo_path(cfg["paths"]["interim"]) / "feasibility"
    out_dir.mkdir(parents=True, exist_ok=True)
    cidx = benign.load_cluster_idx(crawl, cfg)
    t1 = time.perf_counter()
    mid = net.STATS.copy()
    urls = benign.cc_urls_from_index(crawl, panel["domain"], cidx, cfg, seed=cfg["seed"])
    block_sec = time.perf_counter() - t1
    after = net.STATS.copy()
    plan = benign.plan_blocks(
        panel["domain"], cidx, cfg["benign"]["max_blocks_per_domain"], cfg["seed"]
    )
    urls.to_parquet(out_dir / f"{crawl}.parquet", index=False)

    timing_path = out_dir / f"{crawl}_timing.json"
    requests = after["network"] - mid["network"]
    if requests > 0:
        timing = {
            "block_requests": int(requests),
            "blocks_fetched": int(requests - (after["retry"] - mid["retry"])),
            "block_sec": round(block_sec, 1),
            "block_bytes": int(after["bytes"] - mid["bytes"]),
            "retries": int(after["retry"] - mid["retry"]),
        }
        timing_path.write_text(json.dumps(timing, indent=2) + "\n")
    else:
        log.info("%s: all blocks cached, reusing timing from the first run", crawl)
        timing = json.loads(timing_path.read_text())
    idx_file = benign.raw_dir(cfg, "commoncrawl", crawl, "cluster.idx")
    timing.update(
        {
            "cluster_idx_mb": round(idx_file.stat().st_size / 2**20, 1),
            "cluster_idx_blocks": int(len(cidx)),
            "blocks_planned": int(plan["block"].nunique()),
            "domains_with_blocks": int(plan["domain"].nunique()),
        }
    )
    return urls, timing


def feasibility(cfg: dict, tranco: pd.DataFrame, crawls: pd.DataFrame) -> dict:
    """Panel of `feasibility_domains` on the first `feasibility_crawls` crawls of the window."""
    v, b = cfg["verify"], cfg["benign"]
    panel = benign.sample_panel(tranco, v["feasibility_domains"], b["rank_buckets"], cfg["seed"])
    panel["benign_group"] = benign.assign_groups(panel, b["train_domain_share"], cfg["seed"])
    picked = list(crawls["crawl_id"].head(v["feasibility_crawls"]))

    per_crawl, kept = {}, {}
    for crawl in picked:
        urls, timing = _crawl_run(crawl, panel, cfg)
        kept[crawl] = urls
        counts = urls.groupby("domain").size().reindex(panel["domain"], fill_value=0)
        cands = urls.groupby("domain")["n_candidates"].first().reindex(panel["domain"]).fillna(0)
        by_bucket = pd.DataFrame(
            {
                "bucket": panel["bucket"].to_numpy(),
                "kept": counts.to_numpy(),
                "cand": cands.to_numpy(),
            }
        ).groupby("bucket", sort=False)
        per_crawl[crawl] = {
            **timing,
            "urls_kept": int(len(urls)),
            "domains_with_urls": int(urls["domain"].nunique()),
            "non_root_share": round(float(urls["non_root"].mean()), 3) if len(urls) else 0.0,
            "buckets": {
                bucket: {
                    "domains": int(len(g)),
                    "found_share": round(float((g["kept"] > 0).mean()), 3),
                    "mean_kept": round(float(g["kept"].mean()), 2),
                    "median_candidates": float(g["cand"].median()),
                    "at_cap_share": round(float((g["kept"] >= b["urls_per_domain"]).mean()), 3),
                }
                for bucket, g in by_bucket
            },
        }

    first, second = (kept[c] for c in picked[:2])
    common = set(first["domain"]) & set(second["domain"])
    s2 = second[second["domain"].isin(common)]
    repeat = float(s2["surt"].isin(set(first["surt"])).mean()) if len(s2) else 0.0
    return {
        "crawls": picked,
        "panel_domains": int(len(panel)),
        "panel_per_bucket": panel["bucket"].value_counts().to_dict(),
        "panel_train_domains": int((panel["benign_group"] == "train").sum()),
        "per_crawl": per_crawl,
        "second_crawl_repeat_share": round(repeat, 3),
        "second_crawl_new_share": round(1 - repeat, 3),
    }


def projection(cfg: dict, feas: dict, crawls: pd.DataFrame, tranco: pd.DataFrame) -> dict:
    """Full-run requests, time, bytes and benign reuse from the feasibility measurements."""
    b, lay = cfg["benign"], cfg["layout"]
    labels = benign.bucket_labels(b["rank_buckets"])
    bucket_sizes = (
        pd.cut(tranco["rank"], bins=[0, *b["rank_buckets"]], labels=labels)
        .value_counts()
        .reindex(labels, fill_value=0)
    )
    alloc = benign.allocate(b["panel_domains"], bucket_sizes)
    pcs = feas["per_crawl"].values()
    mean_kept = {
        k: float(np.mean([c["buckets"][k]["mean_kept"] for c in pcs if k in c["buckets"]]))
        for k in labels
    }
    yield_per_crawl = float(sum(alloc[k] * mean_kept[k] for k in labels))
    share_t = b["train_domain_share"]
    new = feas["second_crawl_new_share"]
    n_crawls = len(crawls)
    n_in_window = int(crawls["in_window"].sum())
    n_weeks = ((cfg["study"]["end"] - cfg["study"]["start"]).days + 1) // 7
    weeks_per_crawl = n_weeks / n_in_window
    y_e, y_t = yield_per_crawl * (1 - share_t), yield_per_crawl * share_t
    pool_e = y_e + (n_crawls - 1) * y_e * new
    pool_t = y_t + (n_crawls - 1) * y_t * new
    train_crawls = lay["train_weeks"] / weeks_per_crawl + 1
    pool_t_chrono = y_t + (train_crawls - 1) * y_t * new

    modes = {}
    for mode, m in cfg["modes"].items():
        bpw = m["phish_per_week"] * m["benign_ratio"]
        demand_period = weeks_per_crawl * bpw
        stat_draws = (lay["ref_weeks"] + lay["monitor_weeks"]) * bpw
        need_t = lay["train_weeks"] * bpw
        phish_t = lay["train_weeks"] * m["phish_per_week"]
        modes[mode] = {
            "benign_per_week": bpw,
            "chronological_reuse": round(max(1.0, demand_period / max(y_e * new, 1.0)), 2),
            "stationary_reuse": round(max(1.0, stat_draws / max(pool_e, 1.0)), 2),
            "train_ratio_chronological": round(min(need_t, pool_t_chrono) / phish_t, 1),
            "train_ratio_stationary": round(min(need_t, pool_t) / phish_t, 1),
            "target_ratio": m["benign_ratio"],
        }

    timings = list(pcs)
    req_per_domain_crawl = float(
        np.mean([t["blocks_planned"] / feas["panel_domains"] for t in timings])
    )
    # Weighted by blocks: wall time per block actually fetched, throttling and retries included.
    sec_per_req = sum(t["block_sec"] for t in timings) / sum(t["blocks_fetched"] for t in timings)
    bytes_per_req = sum(t["block_bytes"] for t in timings) / sum(
        t["blocks_fetched"] for t in timings
    )
    full_requests = b["panel_domains"] * n_crawls * req_per_domain_crawl
    return {
        "n_crawls": n_crawls,
        "n_crawls_midpoint_in_window": n_in_window,
        "n_weeks": n_weeks,
        "weeks_per_crawl": round(weeks_per_crawl, 2),
        "panel_alloc": {k: int(v) for k, v in alloc.items()},
        "mean_kept_per_domain": {k: round(v, 2) for k, v in mean_kept.items()},
        "urls_per_crawl": round(yield_per_crawl),
        "eval_urls_first_crawl": round(y_e),
        "eval_new_urls_per_later_crawl": round(y_e * new),
        "eval_pool_all_crawls": round(pool_e),
        "train_pool_all_crawls": round(pool_t),
        "requests_per_domain_crawl": round(req_per_domain_crawl, 3),
        "full_requests": round(full_requests),
        "sec_per_request": round(sec_per_req, 2),
        "full_hours_sequential": round(full_requests * sec_per_req / 3600, 1),
        "full_gb_blocks": round(full_requests * bytes_per_req / 2**30, 1),
        "full_gb_cluster_idx": round(
            n_crawls * float(np.mean([t["cluster_idx_mb"] for t in timings])) / 1024, 1
        ),
        "modes": modes,
        "max_reuse": b["max_reuse"],
    }


def _flag(x: float, limit: float) -> str:
    return f"**{x}** (> {limit})" if x > limit else f"{x}"


def render(facts: dict) -> str:
    """Markdown report."""
    g, f, feas, p = facts["git"], facts["files"], facts["feasibility"], facts["projection"]
    op, pdb = g["openphish"], g["phishing_database"]

    def clone_cell(r: dict) -> str:
        how = f"cloned in {r['clone_sec']} s" if r["cloned"] else "existing clone reused"
        return f"{r['git_mb']} MB ({how})"

    cad = op["cadence"]
    cadence_cell = (
        f"median gap {cad['median_gap_h_before']} h until {cad['change_at'][:10]}, then "
        f"{cad['median_gap_h_after']} h (overall {op['median_gap_hours']} h)"
        if cad["change_at"]
        else f"median gap {op['median_gap_hours']} h"
    )
    lines = [
        "# Step 1 verification report",
        "",
        f"Generated {facts['generated_utc']} UTC, wall time {facts['wall_sec']:.0f} s.",
        "Counts only; no URLs. Machine-readable copy: `reports/verification.json`.",
        "",
        "## Phishing sources",
        "",
        "| Fact | Design (Nov 5) | Measured |",
        "|---|---|---|",
        f"| OpenPhish clone | ~15 MB | {clone_cell(op)} |",
        f"| OpenPhish `feed.txt` commits | 12,123, 2024-10-12 to 2026-11-05 | "
        f"{op['feed_commits']['n']:,}, {op['feed_commits']['first'][:10]} to "
        f"{op['feed_commits']['last'][:10]} "
        f"({op['feed_commits_in_window']:,} in the study window) |",
        f"| OpenPhish commit cadence | about every 2 h | **{cadence_cell}** |",
        f"| Phishing.Database blobless clone | avoid 4.4 GB history | {clone_cell(pdb)}, "
        f"{pdb['n_commits']:,} commits |",
    ]
    for layout, s in pdb["links_layouts"].items():
        lines.append(
            f"| Phishing.Database links, {layout} | switch on 2025-12-23 | {s['n']:,} commits, "
            f"{s['first'][:10]} to {s['last'][:10]} |"
        )
    lines += [
        f"| Phishing.Database weeks with link commits | usable weeks counted in step 3 | "
        f"{pdb['weeks_with_link_commits']} |",
        "",
        f"Folder layout files: {', '.join(f'`{x}`' for x in pdb['links_files'] if '/' in x)}.",
        "",
        "## Benign and sensitivity sources",
        "",
    ]
    in_win = [c for c in f["crawls"] if c["in_window"]]
    lines += [
        f"- collinfo lists {f['collinfo_crawls_total']} crawls. "
        f"{len(in_win)} have midpoints in the window; with one neighbour each side, "
        f"**{len(f['crawls'])} crawls**: "
        f"{f['crawls'][0]['crawl_id']} to {f['crawls'][-1]['crawl_id']} (design: 25, before "
        "CC-MAIN-2026-47 was published).",
        f"- Tranco panel list {f['tranco_panel_list']['date']}: "
        f"{f['tranco_panel_list']['rows']:,} domains. End-of-window list: "
        f"{f['tranco_end_list']}.",
    ]
    for name, key, design in (
        ("HuggingFace", "huggingface", "886,181 rows; label meaning unconfirmed"),
        ("UCI PhiUSIIL", "uci", "235,795 rows; likely 1 = legitimate"),
    ):
        d = f[key]
        lines.append(
            f"- {name}: {d['mb']} MB, {d['rows']:,} rows, {len(d['columns'])} columns "
            f"(design: {design}). Label-like columns: {d['label_counts']}. "
            "Label meaning is checked in step 4."
        )
    lines += [
        "",
        f"## Feasibility: {feas['panel_domains']} panel domains x {len(feas['crawls'])} crawls",
        "",
        f"Crawls {', '.join(feas['crawls'])}. Panel per bucket {feas['panel_per_bucket']}, "
        f"{feas['panel_train_domains']} in the train group.",
        "",
        "| Crawl | cluster.idx | Blocks planned (fetched in timed run) | Wall (s) | s/block | "
        "MB | Retries (429/5xx) | "
        "URLs kept | Domains with URLs | Non-root share |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for crawl, c in feas["per_crawl"].items():
        lines.append(
            f"| {crawl} | {c['cluster_idx_mb']} MB, {c['cluster_idx_blocks']:,} blocks | "
            f"{c['blocks_planned']} ({c['blocks_fetched']}) | "
            f"{c['block_sec']} | {c['block_sec'] / c['blocks_fetched']:.2f} | "
            f"{c['block_bytes'] / 2**20:.1f} | "
            f"{c['retries']} | {c['urls_kept']:,} | {c['domains_with_urls']} | "
            f"{c['non_root_share']} |"
        )
    lines += [
        "",
        "The timed run is the first run in which a crawl's blocks were not all cached; blocks "
        "fetched by earlier, interrupted runs are not in its timing. s/block is wall time per "
        "block fetched, so throttling waits and retries are included; it depends on how hard "
        "Common Crawl throttles at the time.",
        "",
        f"URLs per domain by rank bucket (cap {facts['urls_per_domain']}):",
        "",
        "| Crawl | Bucket | Domains | Found share | Mean kept | Median candidates | At cap |",
        "|---|---|---|---|---|---|---|",
    ]
    for crawl, c in feas["per_crawl"].items():
        for bucket, s in c["buckets"].items():
            lines.append(
                f"| {crawl} | {bucket} | {s['domains']} | {s['found_share']} | {s['mean_kept']} | "
                f"{s['median_candidates']:.0f} | {s['at_cap_share']} |"
            )
    lines += [
        "",
        f"Second crawl vs first (same domains): {feas['second_crawl_repeat_share']:.1%} of kept "
        f"URLs repeat, so **{feas['second_crawl_new_share']:.1%} are new** under "
        "earliest-crawl assignment.",
        "",
        "## Full-run projection",
        "",
        f"- {p['n_crawls']} crawls, {p['n_weeks']} weeks, {p['weeks_per_crawl']} weeks per crawl.",
        f"- Panel of {sum(p['panel_alloc'].values()):,} domains: {p['panel_alloc']} "
        "(equal split; the top-1k bucket holds only 1,000 domains, its remainder goes to the "
        "others).",
        f"- Index requests: {p['requests_per_domain_crawl']} per domain per crawl -> "
        f"**{p['full_requests']:,} requests**, **{p['full_hours_sequential']} h** sequential at "
        f"{p['sec_per_request']} s each, {p['full_gb_blocks']} GB of blocks + "
        f"{p['full_gb_cluster_idx']} GB of cluster.idx.",
        f"- Benign URLs: {p['urls_per_crawl']:,} per crawl; "
        f"eval group {p['eval_urls_first_crawl']:,} in the first crawl, "
        f"{p['eval_new_urls_per_later_crawl']:,} new per later crawl, "
        f"{p['eval_pool_all_crawls']:,} over all crawls; "
        f"train group {p['train_pool_all_crawls']:,}.",
        "",
        "| Mode | Benign/week | Reuse, chronological | Reuse, stationary | Train ratio chrono | "
        "Train ratio stationary | Target ratio |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode, m in p["modes"].items():
        lines.append(
            f"| {mode} | {m['benign_per_week']:,} | "
            f"{_flag(m['chronological_reuse'], p['max_reuse'])} | "
            f"{_flag(m['stationary_reuse'], p['max_reuse'])} | "
            f"1:{m['train_ratio_chronological']} | "
            f"1:{m['train_ratio_stationary']} | 1:{m['target_ratio']} |"
        )
    lines += [
        "",
        "Reuse = benign draws / unique URLs available. Chronological: per crawl period, demand vs "
        "the new eval-group URLs a crawl adds. Stationary: reference + monitored weeks vs the "
        "eval-group pool over all crawls. Train ratio: benign per phishing achievable in the "
        "training weeks without duplicates.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Run all acquisitions, the feasibility test and the projection; write the report."""
    cfg = load_config()
    started = time.perf_counter()
    with track("01_acquire", repo_path(cfg["paths"]["runtime"])):
        facts = {"git": acquire_git(cfg)}
        files, crawls, tranco = acquire_files(cfg)
        facts["files"] = files
        facts["feasibility"] = feasibility(cfg, tranco, crawls)
        facts["projection"] = projection(cfg, facts["feasibility"], crawls, tranco)
        facts["generated_utc"] = pd.Timestamp.now("UTC").strftime("%Y-%m-%d %H:%M")
        facts["wall_sec"] = time.perf_counter() - started
        facts["urls_per_domain"] = cfg["benign"]["urls_per_domain"]
        facts["net_stats"] = dict(net.STATS)
        out = repo_path("reports")
        (out / "verification.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "verification_report.md").write_text(render(facts))
        log.info("wrote reports/verification_report.md")


if __name__ == "__main__":
    main()
