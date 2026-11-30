"""Weekly streams (design 2.4, 2.5) and the slices detectors read."""

import numpy as np
import pandas as pd

from src.log import get_logger

log = get_logger("streams")

#: The only columns a label-free consumer may see. Everything else (label, campaign, crawl, group,
#: source, timestamps) differs between classes and would leak the label.
UNLABELED_COLUMNS = ("url_key", "url", "week_key", "synthetic_week")
VIEWS = {"monitored": "eval", "training": "train"}

_PHISH_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.week_key, f.campaign_key, f.domain_key,
       f.crawl_id
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_source s USING (source_key)
WHERE s.source_name = ? AND f.week_key = ? AND f.label = 1
ORDER BY f.url_key
"""
_BENIGN_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.campaign_key, f.domain_key, f.crawl_id
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_source s USING (source_key)
JOIN dim_domain d USING (domain_key)
WHERE s.source_name = ? AND f.label = 0 AND d.benign_group = ? AND f.crawl_id = ?
ORDER BY f.url_key
"""


def _take(pool: pd.DataFrame, n: int, rng: np.random.Generator, what: str) -> pd.DataFrame:
    if n > len(pool):
        log.warning("%s: wanted %d, pool has %d; taking all", what, n, len(pool))
        n = len(pool)
    return pool.iloc[rng.choice(len(pool), size=n, replace=False)] if n else pool.iloc[:0]


def build_stream(
    con,
    week_key: int,
    mode: str,
    cfg: dict,
    seed: int,
    view: str = "monitored",
    phish_source: str = "OpenPhish",
    benign_source: str = "CommonCrawl",
) -> pd.DataFrame:
    """One week of traffic: the week's phishing subsample plus benign URLs at the mode's ratio.

    `view` "monitored" draws benign from eval-group domains, "training" from train-group domains;
    both views share the same phishing URLs. Benign URLs blend the week's two nearest crawls by
    weight and are drawn without replacement within the week.
    """
    if view not in VIEWS:
        raise ValueError(f"view must be one of {list(VIEWS)}, got {view!r}")
    m = cfg["modes"][mode]
    rng = np.random.default_rng([seed, int(week_key)])
    phish = con.execute(_PHISH_SQL, [phish_source, int(week_key)]).df()
    phish = _take(phish, min(m["phish_per_week"], len(phish)), rng, f"week {week_key} phishing")

    crawl_a, crawl_b, w_a = con.execute(
        "SELECT crawl_a, crawl_b, blend_weight_a FROM dim_week WHERE week_key = ?", [int(week_key)]
    ).fetchone()
    n_benign = len(phish) * m["benign_ratio"]
    n_a = int(round(n_benign * w_a)) if crawl_a != crawl_b else n_benign
    parts = []
    for crawl, n in ((crawl_a, n_a), (crawl_b, n_benign - n_a)):
        if n == 0:
            continue
        pool = con.execute(_BENIGN_SQL, [benign_source, VIEWS[view], crawl]).df()
        parts.append(_take(pool, n, rng, f"week {week_key} {view} benign {crawl}"))
    benign = pd.concat(parts, ignore_index=True).assign(week_key=int(week_key))
    benign = benign.drop_duplicates("url_key")  # the two crawls hold disjoint URLs; guard anyway
    stream = pd.concat([phish, benign], ignore_index=True)
    stream = stream.iloc[rng.permutation(len(stream))].reset_index(drop=True)
    stream["week_key"] = stream["week_key"].astype("int64")
    return stream


def build_stationary_run(
    con, mode: str, cfg: dict, base_seed: int, seed: int, exclude_families: tuple = ()
) -> dict[str, pd.DataFrame]:
    """Stationary background run (design 2.5). Built in step 5."""
    raise NotImplementedError("design step 5")


def reuse_factor(stream: pd.DataFrame) -> float:
    """Benign draws / distinct benign URLs (all rows when the stream has no label)."""
    rows = stream[stream["label"] == 0] if "label" in stream else stream
    return float(len(rows) / rows["url_key"].nunique()) if len(rows) else float("nan")


def risky_slice(
    df: pd.DataFrame, scores: np.ndarray, cutoff: float
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(rows scoring above `cutoff`, the rest)."""
    mask = np.asarray(scores) > cutoff
    return df[mask], df[~mask]


def novel_slice(
    df: pd.DataFrame, novelty: np.ndarray, cutoff: float
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(rows with novelty above `cutoff`, the rest)."""
    mask = np.asarray(novelty) > cutoff
    return df[mask], df[~mask]


def drop_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only `UNLABELED_COLUMNS`: the single gate between labeled data and signals."""
    return df[[c for c in UNLABELED_COLUMNS if c in df.columns]].copy()
