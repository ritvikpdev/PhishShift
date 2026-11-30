"""Walking skeleton entry point (design step 2): writes reports/skeleton/.

Benign URLs come from the step 1 feasibility sample (data/interim/feasibility), so the skeleton
sends no network requests.
"""

import pandas as pd

from src import benign
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import run_skeleton

log = get_logger("run_02")


def skeleton_benign(cfg: dict) -> pd.DataFrame:
    """Feasibility URLs for the first `skeleton.crawls` crawls, with bucket, group and midpoint."""
    sk, b = cfg["skeleton"], cfg["benign"]
    crawls = benign.crawls_in_window(
        benign.load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"]
    ).head(sk["crawls"])
    tranco = benign.tranco_for_date(b["panel_tranco_date"], cfg)
    panel = benign.sample_panel(tranco, sk["domains"], b["rank_buckets"], cfg["seed"])
    panel["benign_group"] = benign.assign_groups(panel, b["train_domain_share"], cfg["seed"])
    feas = repo_path(cfg["paths"]["interim"]) / "feasibility"
    urls = pd.concat([pd.read_parquet(feas / f"{c}.parquet") for c in crawls["crawl_id"]])
    missing = set(urls["domain"]) - set(panel["domain"])
    if missing:
        raise ValueError(f"{len(missing)} feasibility domains are not in the skeleton panel")
    out = urls.merge(panel[["domain", "bucket", "benign_group"]], on="domain").merge(
        crawls[["crawl_id", "midpoint"]].rename(columns={"midpoint": "crawl_midpoint"}),
        on="crawl_id",
    )
    log.info(
        "skeleton benign: %d URLs, %d domains, %d crawls",
        len(out),
        out["domain"].nunique(),
        len(crawls),
    )
    return out[["url", "domain", "crawl_id", "crawl_midpoint", "benign_group", "bucket"]]


def main() -> None:
    """Run the skeleton on real data."""
    cfg = load_config()
    with track("02_skeleton", repo_path(cfg["paths"]["runtime"])):
        feed = benign.raw_dir(cfg, "git", "openphish_public_feed")
        run_skeleton(cfg, feed, skeleton_benign(cfg), repo_path("reports/skeleton"))


if __name__ == "__main__":
    main()
