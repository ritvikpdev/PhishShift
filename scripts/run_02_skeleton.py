"""Walking skeleton entry point (design step 2): writes reports/skeleton/.

Benign URLs come from `benign.source` (real Common Crawl data already on disk), restricted to the
first `skeleton.crawls` crawls; no network requests. Outputs record the benign provenance.
"""

from src import benign
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import run_skeleton

log = get_logger("run_02")


def main() -> None:
    """Run the skeleton on real data."""
    cfg = load_config()
    with track("02_skeleton", repo_path(cfg["paths"]["runtime"])):
        pool = benign.load_benign_pool(cfg)
        first = sorted(
            pool["crawl_id"].unique(),
            key=lambda c: pool.loc[pool.crawl_id == c, "crawl_midpoint"].iloc[0],
        )
        pool = pool[pool["crawl_id"].isin(first[: cfg["skeleton"]["crawls"]])]
        prov = benign.benign_provenance(pool, cfg)
        log.info("benign provenance: %s", prov)
        feed = benign.raw_dir(cfg, "git", "openphish_public_feed")
        run_skeleton(cfg, feed, pool, repo_path("reports/skeleton"), provenance=prov)


if __name__ == "__main__":
    main()
