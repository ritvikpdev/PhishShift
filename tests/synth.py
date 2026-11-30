"""Synthetic fixtures: phishing/benign URLs, a feed git repo, a small config. No network."""

import copy
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config

PHISH_WORDS = ["secure", "login", "verify", "account", "update", "signin", "wallet", "billing"]
PHISH_TLDS = ["xyz", "top", "info", "shop"]
BENIGN_WORDS = ["news", "blog", "docs", "shop", "about", "help", "products", "careers"]


def phish_urls(n: int, seed: int, start: int = 0) -> list[str]:
    """Phishing-like URLs; index i always gives the same URL for a given seed."""
    rng = np.random.default_rng(seed)
    w = rng.integers(0, len(PHISH_WORDS), size=(start + n, 3))
    t = rng.integers(0, len(PHISH_TLDS), size=start + n)
    return [
        f"http://{PHISH_WORDS[w[i, 0]]}-{PHISH_WORDS[w[i, 1]]}{i}.{PHISH_TLDS[t[i]]}"
        f"/{PHISH_WORDS[w[i, 2]]}/auth.php?id={i * 7919 % 100000}"
        for i in range(start, start + n)
    ]


def benign_frame(
    n_domains: int, urls_per_domain: int, crawls: list[tuple[str, str]], seed: int
) -> pd.DataFrame:
    """Benign rows for each crawl: url, domain, crawl_id, crawl_midpoint, benign_group, bucket."""
    rng = np.random.default_rng(seed)
    rows = []
    for c, (crawl, mid) in enumerate(crawls):
        for d in range(n_domains):
            for k in range(urls_per_domain):
                word = BENIGN_WORDS[rng.integers(len(BENIGN_WORDS))]
                rows.append(
                    {
                        "url": f"https://www.site{d}.com/{word}/article-{c}-{k}",
                        "domain": f"site{d}.com",
                        "crawl_id": crawl,
                        "crawl_midpoint": pd.Timestamp(mid, tz="UTC"),
                        "benign_group": "train" if d % 10 < 3 else "eval",
                        "bucket": "1-1000",
                    }
                )
    return pd.DataFrame(rows)


def feed_repo(
    path: Path, start: str, days: int, per_snapshot: int, new_per_snapshot: int, seed: int
) -> Path:
    """Git repo whose feed.txt gets a snapshot at 00:00, 05:00 and 12:00 UTC every day.

    Built in one `git fast-import` run. Each snapshot is a sliding window over `phish_urls`.
    """
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    t0 = pd.Timestamp(start, tz="UTC")
    times = [t0 + pd.Timedelta(days=d, hours=h) for d in range(days) for h in (0, 5, 12)]
    pool = phish_urls(per_snapshot + new_per_snapshot * len(times), seed)
    chunks = []
    for i, ts in enumerate(times):
        lo = i * new_per_snapshot
        content = ("\n".join(pool[lo : lo + per_snapshot]) + "\n").encode()
        msg = f"snapshot {i}".encode()
        stamp = f"test <test@example.invalid> {int(ts.timestamp())} +0000"
        chunks.append(
            b"commit refs/heads/main\n"
            + f"committer {stamp}\n".encode()
            + f"data {len(msg)}\n".encode()
            + msg
            + b"\nM 100644 inline feed.txt\n"
            + f"data {len(content)}\n".encode()
            + content
            + b"\n"
        )
    subprocess.run(
        ["git", "-C", str(path), "fast-import", "--quiet"], input=b"".join(chunks), check=True
    )
    return path


def small_cfg(tmp_path: Path) -> dict:
    """Project config scaled down for fast tests; paths point into `tmp_path`."""
    cfg = copy.deepcopy(load_config())
    cfg["features"].update(
        char_min_df=1, char_max_features=5000, token_min_df=2, hash_features=2**12
    )
    cfg["skeleton"].update(phish_per_week=10)
    cfg["explain"].update(min_count=2)
    cfg["patterns"].update(token_min_count=2)
    cfg["paths"] = {k: str(tmp_path / Path(v).name) for k, v in cfg["paths"].items()}
    return cfg
