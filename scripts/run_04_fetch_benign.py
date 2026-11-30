"""Background fetch of the benign panel's URLs for every crawl (input to design step 4).

Resumable: cached index blocks and finished per-crawl parquet files are reused, so rerunning
`make fetch-benign` continues where it stopped. Writes data/interim/benign/.
"""

from src import benign
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track

log = get_logger("run_04_fetch")


def main() -> None:
    """Sample the fixed panel, assign domain groups, fetch every crawl of the window."""
    cfg = load_config()
    b = cfg["benign"]
    out = repo_path(cfg["paths"]["interim"]) / "benign"
    with track("04_fetch_benign", repo_path(cfg["paths"]["runtime"])):
        crawls = benign.crawls_in_window(
            benign.load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"]
        )
        tranco = benign.tranco_for_date(b["panel_tranco_date"], cfg)
        panel = benign.sample_panel(tranco, b["panel_domains"], b["rank_buckets"], cfg["seed"])
        panel["benign_group"] = benign.assign_groups(panel, b["train_domain_share"], cfg["seed"])
        out.mkdir(parents=True, exist_ok=True)
        panel.to_parquet(out / "panel.parquet", index=False)
        order = benign.spread_order(len(crawls), b["planned_crawls"])
        crawl_ids = list(crawls["crawl_id"].iloc[order])
        log.info("fetch order: %s", crawl_ids)
        summary = benign.fetch_pool(crawl_ids, panel, cfg, seed=cfg["seed"], out_dir=out / "urls")
        summary.to_csv(out / "fetch_summary.csv", index=False)
        log.info("done: %d crawls, %d URLs", len(summary), summary["urls"].sum())


if __name__ == "__main__":
    main()
