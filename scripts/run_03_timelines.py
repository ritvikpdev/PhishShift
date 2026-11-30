"""Full phishing timelines and campaigns (design step 3).

Writes data/interim/phish/{openphish,phishing_database,snapshot_sizes}.parquet and
reports/phishing_timelines.{md,json} (counts only, no URLs). Stops with an error if a campaign
exceeds `campaigns.max_campaign_share` (design: stop and ask).
"""

import json

import numpy as np
import pandas as pd

from src import benign, campaigns, timeline
from src.config import load_config, repo_path
from src.gitrepo import commits, path_history
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.url_parser import canonicalize

log = get_logger("run_03")
PDB_SPECS = [
    ":(glob)phishing-links-NEW-last-hour.txt",
    ":(glob)phishing-links-NEW-last-hour/*.txt",
]


def _canonical_unique(tl: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Canonicalize, merge duplicates, keep URLs first seen inside [start, end)."""
    tl = tl.assign(url=tl["url_raw"].map(canonicalize))
    bad = tl["url"].isna()
    log.info("canonicalize: %d in, %d dropped (unparsable or no host)", len(tl), bad.sum())
    tl = (
        tl[~bad]
        .groupby("url", as_index=False)
        .agg(
            first_seen=("first_seen", "min"),
            last_seen=("last_seen", "max"),
            n_snapshots=("n_snapshots", "sum"),
        )
    )
    inside = (tl["first_seen"] >= start) & (tl["first_seen"] < end)
    log.info("window: %d in, %d dropped (first seen outside the study)", len(tl), (~inside).sum())
    return tl[inside].reset_index(drop=True)


def openphish(cfg: dict, start: pd.Timestamp, end: pd.Timestamp) -> tuple[pd.DataFrame, dict]:
    """Harmonised OpenPhish timeline with campaigns; facts for the report."""
    ph, c = cfg["phishing"], cfg["campaigns"]
    repo = benign.raw_dir(cfg, "git", "openphish_public_feed")
    path = cfg["sources"]["openphish_file"]
    out = repo_path(cfg["paths"]["interim"]) / "phish"
    out.mkdir(parents=True, exist_ok=True)

    sizes = timeline.snapshot_sizes(repo, path)
    sizes.to_parquet(out / "snapshot_sizes.parquet", index=False)
    cap_at = timeline.detect_cap_change(sizes, ph["cap_window_days"])
    daily = sizes.set_index("committed_at")["n_urls"].resample("D").max().dropna()
    w = ph["cap_window_days"]

    tol = pd.Timedelta(minutes=ph["snapshot_tolerance_min"])
    log_ = commits(repo, path)
    log_ = log_[(log_["committed_at"] >= start - tol) & (log_["committed_at"] < end + tol)]
    snaps = timeline.select_snapshots(log_, ph["snapshot_hours_utc"], ph["snapshot_tolerance_min"])
    in_study = (snaps["slot"] >= start) & (snaps["slot"] < end)
    coverage = timeline.snapshot_coverage(snaps[in_study], ph["snapshot_hours_utc"])

    tl = _canonical_unique(timeline.build_timeline(repo, path, snaps), start, end)
    tl["campaign"] = campaigns.campaign_groups(
        tl["url"], c["shingle"], c["jaccard"], c["num_perm"], cfg["seed"]
    )
    tl = campaigns.lock_to_earliest(tl)
    moved = int((tl["week_key"] != timeline.assign_week(tl["first_seen"])).sum())
    if tl.groupby("campaign")["week_key"].nunique().max() > 1:
        raise AssertionError("a campaign spans two weeks after locking")
    tl.to_parquet(out / "openphish.parquet", index=False)

    report = campaigns.campaign_report(tl, c["report_top_n"])
    facts = {
        "commits_total": int(len(sizes)),
        "cap": {
            "change_day": str(cap_at.date()) if cap_at is not None else None,
            "before": float(daily.iloc[:w].median()),
            "after": float(daily.iloc[-w:].median()),
        },
        "snapshots_kept": int(len(snaps)),
        "weeks_with_empty_slots": int((coverage["empty"] > 0).sum()),
        "empty_slots": int(coverage["empty"].clip(lower=0).sum()),
        "urls": int(len(tl)),
        "campaigns": int(tl["campaign"].nunique()),
        "campaigns_multi_url": int((tl.groupby("campaign").size() > 1).sum()),
        "urls_in_multi_url_campaigns": int(
            tl.groupby("campaign")["url"].transform("size").gt(1).sum()
        ),
        "urls_moved_by_locking": moved,
        "largest_campaigns": report.to_dict("records"),
    }
    return tl, facts | {"coverage": coverage}


def phishing_database(
    cfg: dict, start: pd.Timestamp, end: pd.Timestamp
) -> tuple[pd.DataFrame, dict]:
    """Phishing.Database NEW-last-hour links (not thinned): timeline, weekly and usable weeks."""
    r = cfg["replication"]
    repo = benign.raw_dir(cfg, "git", "phishing_database")
    hist = path_history(repo, PDB_SPECS)
    hist = hist[~hist["path"].str.endswith(".manifest.txt")]
    tl = _canonical_unique(timeline.build_file_timeline(repo, hist), start, end)
    tl["week_key"] = timeline.assign_week(tl["first_seen"]).to_numpy()
    tl.to_parquet(
        repo_path(cfg["paths"]["interim"]) / "phish" / "phishing_database.parquet", index=False
    )
    weekly = tl.groupby("week_key").size()
    usable = timeline.usable_weeks(weekly, r["min_urls_per_week"], r["max_week_factor"])
    spikes = weekly[weekly > r["max_week_factor"] * weekly.median()]
    return tl, {
        "file_versions": int(len(hist)),
        "urls": int(len(tl)),
        "weeks_with_urls": int(len(weekly)),
        "median_week": float(weekly.median()),
        "usable_weeks": int(usable.sum()),
        "spike_weeks": {int(k): int(v) for k, v in spikes.items()},
    }


def weekly_needs(tl: pd.DataFrame, cfg: dict, weeks: pd.Series) -> tuple[pd.DataFrame, dict]:
    """URLs per study week vs each mode's weekly phishing need."""
    counts = tl.groupby("week_key").size().reindex(weeks, fill_value=0)
    needs = {
        "realistic (stationary H2)": cfg["modes"]["realistic"]["phish_per_week"],
        "realistic chronological": cfg["modes"]["realistic"]["chronological_phish_per_week"],
        "dev": cfg["modes"]["dev"]["phish_per_week"],
    }
    short = {name: int((counts < n).sum()) for name, n in needs.items()}
    return counts, {"needs": needs, "weeks_short": short}


def render(f: dict, counts: pd.Series) -> str:
    op, pdb, need = f["openphish"], f["phishing_database"], f["needs"]
    q = counts.describe(percentiles=[0.1, 0.5, 0.9])
    by_year = counts.groupby(
        pd.Series([f"{k // 100}W{k % 100:02d}" for k in counts.index], index=counts.index).str[:4]
    ).median()
    top = pd.DataFrame(op["largest_campaigns"])[["size", "share", "weeks_spanned"]].head(10)
    lines = [
        "# Step 3: phishing timelines and campaigns",
        "",
        "Counts only; no URLs. Machine-readable copy: `reports/phishing_timelines.json`.",
        "",
        "## OpenPhish (thinned to the snapshots nearest 00:00 and 12:00 UTC)",
        "",
        f"- {op['commits_total']:,} commits; {op['snapshots_kept']:,} snapshots kept; "
        f"{op['empty_slots']} empty slots in {op['weeks_with_empty_slots']} weeks.",
        f"- **Snapshot cap:** about {op['cap']['before']:.0f} URLs before, "
        f"{op['cap']['after']:.0f} "
        f"after; change day **{op['cap']['change_day']}**.",
        f"- {op['urls']:,} distinct canonical URLs first seen in the study window, in "
        f"{op['campaigns']:,} campaigns ({op['campaigns_multi_url']:,} with more than one URL, "
        f"holding {op['urls_in_multi_url_campaigns']:,} URLs). Locking moved "
        f"{op['urls_moved_by_locking']:,} URLs to an earlier week. No campaign spans two weeks.",
        "",
        f"Largest campaigns (share of all URLs; limit {f['max_campaign_share']:.0%}):",
        "",
        markdown_table(top),
        "## URLs per week vs need",
        "",
        f"Per study week: min {q['min']:.0f}, 10th percentile {q['10%']:.0f}, median "
        f"{q['50%']:.0f}, 90th percentile {q['90%']:.0f}, max {q['max']:.0f}.",
        "",
        "| Mode | Phishing per week | Weeks short |",
        "|---|---|---|",
        *[
            f"| {m} | {n} | {need['weeks_short'][m]} of {len(counts)} |"
            for m, n in need["needs"].items()
        ],
        "",
        "Median URLs per week by year: "
        + ", ".join(f"{y}: {v:,.0f}" for y, v in by_year.items())
        + ".",
        "",
        "## Phishing.Database (replication; not thinned)",
        "",
        f"- {pdb['file_versions']:,} link-file versions, {pdb['urls']:,} distinct canonical URLs, "
        f"{pdb['weeks_with_urls']} weeks with URLs, median {pdb['median_week']:,.0f} per week.",
        f"- **Usable weeks: {pdb['usable_weeks']}** "
        f"(at least {f['replication_min']} URLs and at most "
        f"{f['replication_factor']}x the median). Backlog-dump weeks excluded: "
        + (", ".join(f"{k} ({v:,})" for k, v in pdb["spike_weeks"].items()) or "none")
        + ".",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Build both timelines, check campaigns and weekly volume, write the report."""
    cfg = load_config()
    start = pd.Timestamp(cfg["study"]["start"], tz="UTC")
    end = pd.Timestamp(cfg["study"]["end"], tz="UTC") + pd.Timedelta(days=1)
    with track("03_timelines", repo_path(cfg["paths"]["runtime"])):
        tl, op = openphish(cfg, start, end)
        coverage = op.pop("coverage")
        weeks = pd.Series(pd.date_range(start, end - pd.Timedelta(days=1), freq="W-MON")).pipe(
            timeline.assign_week
        )
        counts, need = weekly_needs(tl, cfg, weeks)
        _, pdb = phishing_database(cfg, start, end)
        facts = {
            "openphish": op,
            "phishing_database": pdb,
            "needs": need,
            "weekly_counts": {int(k): int(v) for k, v in counts.items()},
            "snapshot_coverage": coverage.to_dict("records"),
            "max_campaign_share": cfg["campaigns"]["max_campaign_share"],
            "replication_min": cfg["replication"]["min_urls_per_week"],
            "replication_factor": cfg["replication"]["max_week_factor"],
        }
        out = repo_path("reports")
        (out / "phishing_timelines.json").write_text(
            json.dumps(facts, indent=2, default=str) + "\n"
        )
        (out / "phishing_timelines.md").write_text(render(facts, counts))
        largest = max((c["share"] for c in op["largest_campaigns"]), default=0.0)
        if largest > cfg["campaigns"]["max_campaign_share"]:
            raise SystemExit(
                f"largest campaign holds {largest:.2%} of URLs, above max_campaign_share: "
                "stop and ask"
            )
        log.info("wrote reports/phishing_timelines.md; median %s URLs/week", np.median(counts))


if __name__ == "__main__":
    main()
