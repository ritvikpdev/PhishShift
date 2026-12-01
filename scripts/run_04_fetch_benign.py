"""Fetch the benign panel's URLs from Common Crawl (input to design step 4). Resumable.

    python -m scripts.run_04_fetch_benign              # every crawl, coarse to fine (one machine)
    python -m scripts.run_04_fetch_benign --part 2     # one machine's share (benign.fetch_parts)
    python -m scripts.run_04_fetch_benign --crawls CC-MAIN-2025-18   # named crawls only
    python -m scripts.run_04_fetch_benign --status     # which planned crawls are finished

Parts 2 and 3, and --crawls, need the first crawl's finished file
(data/interim/benign/urls/<first crawl>.parquet) from the machine running part 1. Finished
crawls appear as data/interim/benign/urls/<crawl>.parquet.
Only Common Crawl's index files and the Tranco list are downloaded; no website is ever visited.
"""

import argparse
import sys
import time

import pandas as pd

from src import benign, net
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track

log = get_logger("run_04_fetch")


def panel_for(cfg: dict, out) -> pd.DataFrame:
    """The fixed panel (seeded, from the Tranco list); must match an existing panel.parquet."""
    b = cfg["benign"]
    tranco = benign.tranco_for_date(b["panel_tranco_date"], cfg)
    panel = benign.sample_panel(tranco, b["panel_domains"], b["rank_buckets"], cfg["seed"])
    panel["benign_group"] = benign.assign_groups(panel, b["train_domain_share"], cfg["seed"])
    path = out / "panel.parquet"
    if path.exists():
        old = pd.read_parquet(path)
        if not old.reset_index(drop=True).equals(panel.reset_index(drop=True)):
            sys.exit(
                f"{path} differs from the panel built here: check config.yaml and the code version"
            )
    else:
        out.mkdir(parents=True, exist_ok=True)
        panel.to_parquet(path, index=False)
    return panel


def fetch_with_restarts(crawl_ids: list[str], panel: pd.DataFrame, cfg: dict, urls_dir):
    """`benign.fetch_pool`, restarted after a cool-down when a block keeps failing (Common
    Crawl throttling): finished blocks come from the cache, so a restart loses nothing."""
    b = cfg["benign"]
    for attempt in range(b["fetch_restarts"] + 1):  # loop over restarts
        try:
            return benign.fetch_pool(crawl_ids, panel, cfg, seed=cfg["seed"], out_dir=urls_dir)
        except net.FetchError as err:
            if attempt == b["fetch_restarts"]:
                raise
            log.warning(
                "restart %d/%d in %d s after: %s",
                attempt + 1,
                b["fetch_restarts"],
                b["fetch_cooldown_sec"],
                err,
            )
            time.sleep(b["fetch_cooldown_sec"])
    raise AssertionError("unreachable")


def status(cfg: dict, urls_dir) -> None:
    """Print each planned crawl, its part, and whether its file is finished."""
    crawls = benign.crawls_in_window(
        benign.load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"]
    )
    month = crawls.set_index("crawl_id")["midpoint"].dt.strftime("%Y-%m")
    rows = []
    for part, ids in sorted((int(k), v) for k, v in cfg["benign"]["fetch_parts"].items()):
        for c in ids:
            f = urls_dir / f"{c}.parquet"
            n = len(pd.read_parquet(f)) if f.exists() else None
            rows.append((part, c, month[c], "done" if n is not None else "missing", n))
    done = sum(r[3] == "done" for r in rows)
    log.info("planned crawls finished: %d of %d", done, len(rows))
    for part, c, m, state, n in rows:
        log.info("part %d  %s  (%s)  %-7s %s", part, c, m, state, f"{n:,} URLs" if n else "")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--part", type=int, help="fetch only this machine's share (1, 2 or 3)")
    parser.add_argument(
        "--crawls", nargs="+", help="fetch only these planned crawls (work moved to this machine)"
    )
    parser.add_argument("--status", action="store_true", help="show which planned crawls are done")
    args = parser.parse_args()
    cfg = load_config()
    b = cfg["benign"]
    out = repo_path(cfg["paths"]["interim"]) / "benign"
    urls_dir = out / "urls"
    if args.status:
        status(cfg, urls_dir)
        return
    if args.part and args.crawls:
        sys.exit("give --part or --crawls, not both")
    suffix = f"_part{args.part}" if args.part else ("_crawls" if args.crawls else "")
    with track(f"04_fetch_benign{suffix}", repo_path(cfg["paths"]["runtime"])):
        crawls = benign.crawls_in_window(
            benign.load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"]
        )
        panel = panel_for(cfg, out)
        if args.part or args.crawls:
            crawl_ids = (
                benign.part_crawls(cfg, args.part)
                if args.part
                else benign.chosen_crawls(cfg, args.crawls)
            )
            first = urls_dir / f"{crawl_ids[0]}.parquet"
            if args.part != 1 and not first.exists():
                sys.exit(
                    f"Missing {first}. Copy {first.name} from the shared folder into {urls_dir}/ "
                    "first (part 1 produces it), then run this command again."
                )
        else:
            crawl_ids = list(
                crawls["crawl_id"].iloc[benign.spread_order(len(crawls), b["planned_crawls"])]
            )
        log.info("fetch order: %s", crawl_ids)
        summary = fetch_with_restarts(crawl_ids, panel, cfg, urls_dir)
        summary.to_csv(out / f"fetch_summary{suffix}.csv", index=False)
        log.info(
            "done: %d crawls, %d URLs; finished files are in %s",
            len(summary),
            summary["urls"].sum(),
            urls_dir,
        )


if __name__ == "__main__":
    main()
