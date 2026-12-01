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


def cycle_draws(n_pool: int, sizes: list[int], rng: np.random.Generator) -> list[np.ndarray]:
    """Index draws into a pool of `n_pool`, one per entry of `sizes`, in order.

    Without replacement until the pool is exhausted, then a fresh permutation, so every index's use
    count differs by at most 1. No draw repeats an index; a draw larger than the pool is capped.
    """
    out, perm, pos = [], rng.permutation(n_pool), 0
    for size in sizes:
        size = min(int(size), n_pool)
        if pos + size <= n_pool:
            out.append(perm[pos : pos + size])
            pos += size
            continue
        head = perm[pos:]
        fresh = rng.permutation(n_pool)
        fresh = np.concatenate([fresh[~np.isin(fresh, head)], fresh[np.isin(fresh, head)]])
        need = size - len(head)
        out.append(np.concatenate([head, fresh[:need]]))
        perm, pos = fresh, need
    return out


_PHISH_ALL_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.week_key, f.campaign_key, f.domain_key,
       f.crawl_id, c.family_id
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_source s USING (source_key)
JOIN dim_campaign c USING (campaign_key)
WHERE s.source_name = ? AND f.label = 1
ORDER BY f.url_key
"""
_BENIGN_ALL_SQL = """
SELECT f.url_key, u.url_canonical AS url, f.label, f.campaign_key, f.domain_key, f.crawl_id,
       d.benign_group
FROM fact_url_observation f
JOIN dim_url u USING (url_key)
JOIN dim_source s USING (source_key)
JOIN dim_domain d USING (domain_key)
WHERE s.source_name = ? AND f.label = 0
ORDER BY f.url_key
"""


def _benign_weeks(
    pool: pd.DataFrame, sizes: list[int], weeks: list, rng: np.random.Generator
) -> pd.DataFrame:
    """Concatenate cycled draws from `pool`, labelled with `weeks`."""
    if pool.empty:
        return pool.assign(week=pd.Series(dtype="int64"))
    parts = [
        pool.iloc[idx].assign(week=w)
        for idx, w in zip(cycle_draws(len(pool), sizes, rng), weeks, strict=True)
    ]
    short = sum(max(0, s - len(pool)) for s in sizes)
    if short:
        log.warning(
            "benign pool of %d is smaller than a week's draw; %d draws capped", len(pool), short
        )
    return pd.concat(parts, ignore_index=True)


def build_chronological_run(
    con,
    mode: str,
    cfg: dict,
    seed: int,
    week_keys: list[int],
    view: str = "monitored",
    phish_per_week: int | None = None,
    phish_source: str = "OpenPhish",
    benign_source: str = "CommonCrawl",
) -> pd.DataFrame:
    """Consecutive weeks of one view, with benign reuse under control (design 2.4).

    Like `build_stream` per week, but each crawl's benign pool is drawn without replacement across
    the run's weeks until exhausted, then cycled. `phish_per_week` overrides the mode's count.
    """
    if view not in VIEWS:
        raise ValueError(f"view must be one of {list(VIEWS)}, got {view!r}")
    m = cfg["modes"][mode]
    n_phish = phish_per_week or m["phish_per_week"]
    phish = []
    for w in week_keys:  # loop over weeks
        rng = np.random.default_rng([seed, int(w)])
        p = con.execute(_PHISH_SQL, [phish_source, int(w)]).df()
        phish.append(_take(p, min(n_phish, len(p)), rng, f"week {w} phishing"))
    phish = pd.concat(phish, ignore_index=True)
    blend = (
        con.execute("SELECT week_key, crawl_a, crawl_b, blend_weight_a FROM dim_week")
        .df()
        .set_index("week_key")
        .loc[list(week_keys)]
    )
    n_week = phish.groupby("week_key").size().reindex(week_keys, fill_value=0) * m["benign_ratio"]
    n_a = np.where(
        blend["crawl_a"] == blend["crawl_b"], n_week, np.rint(n_week * blend["blend_weight_a"])
    )
    demand = pd.DataFrame(
        {
            "week_key": list(week_keys) * 2,
            "crawl": list(blend["crawl_a"]) + list(blend["crawl_b"]),
            "n": list(n_a.astype(int)) + list((n_week.to_numpy() - n_a).astype(int)),
        }
    )
    demand = demand[demand["n"] > 0]
    benign = con.execute(_BENIGN_ALL_SQL, [benign_source]).df()
    benign = benign[benign["benign_group"] == VIEWS[view]].drop(columns="benign_group")
    rng = np.random.default_rng([seed, 0])
    parts = []
    for crawl, d in demand.groupby("crawl", sort=True):  # loop over crawls
        pool = benign[benign["crawl_id"] == crawl].reset_index(drop=True)
        drawn = _benign_weeks(pool, d["n"].tolist(), d["week_key"].tolist(), rng)
        parts.append(drawn.rename(columns={"week": "week_key"}))
    out = pd.concat([phish, *parts], ignore_index=True)
    out["week_key"] = out["week_key"].astype("int64")
    order = np.random.default_rng([seed, 1]).permutation(len(out))
    return out.iloc[order].sort_values("week_key", kind="stable").reset_index(drop=True)


def build_stationary_run(
    con, mode: str, cfg: dict, base_seed: int, seed: int, exclude_families: tuple = ()
) -> dict[str, pd.DataFrame]:
    """Stationary background run (design 2.5): keys `training` and `monitored`.

    Phishing campaigns (minus `exclude_families`) are assigned whole to synthetic weeks
    1..train+ref+monitor. `base_seed` fixes the training weeks' campaigns and benign draws (and the
    anchor's), so one retrain serves every `seed`; `seed` re-draws the reference and monitored weeks
    from the rest. Benign: train-group URLs for the training view, eval-group for the monitored
    view, all crawls pooled, cycled without replacement. Column `synthetic_week`.
    """
    lay, m = cfg["layout"], cfg["modes"][mode]
    n_train, n_total = (
        lay["train_weeks"],
        lay["train_weeks"] + lay["ref_weeks"] + lay["monitor_weeks"],
    )
    bpw = m["phish_per_week"] * m["benign_ratio"]
    phish = con.execute(_PHISH_ALL_SQL, ["OpenPhish"]).df()
    if exclude_families:
        drop = phish["family_id"].isin(list(exclude_families))
        log.info(
            "stationary: %d phishing in, %d dropped (excluded families)", len(phish), drop.sum()
        )
        phish = phish[~drop]
    camps = np.sort(phish["campaign_key"].unique())
    base = np.random.default_rng([base_seed, 1])
    week_of = pd.Series(base.integers(1, n_total + 1, size=len(camps)), index=camps)
    later = week_of > n_train
    week_of[later] = np.random.default_rng([seed, 1]).integers(
        n_train + 1, n_total + 1, later.sum()
    )
    phish = phish.assign(synthetic_week=phish["campaign_key"].map(week_of).to_numpy())

    def subsample(rows: pd.DataFrame, s: int) -> pd.DataFrame:
        r = np.random.default_rng([s, 2])
        key = rows.assign(_r=r.random(len(rows))).sort_values(["synthetic_week", "_r"])
        return key.groupby("synthetic_week").head(m["phish_per_week"]).drop(columns="_r")

    train_ph = subsample(phish[phish["synthetic_week"] <= n_train], base_seed)
    later_ph = subsample(phish[phish["synthetic_week"] > n_train], seed)
    benign = con.execute(_BENIGN_ALL_SQL, ["CommonCrawl"]).df()

    def benign_for(group: str, weeks: list[int], s: int) -> pd.DataFrame:
        return _group_draw(benign, group, weeks, bpw, s)

    train_weeks = list(range(1, n_train + 1))
    later_weeks = list(range(n_train + 1, n_total + 1))
    training = pd.concat([train_ph, benign_for("train", train_weeks, base_seed)], ignore_index=True)
    training = training.drop_duplicates("url_key")
    monitored = pd.concat(
        [
            train_ph,
            later_ph,
            benign_for("eval", train_weeks, base_seed),
            benign_for("eval", later_weeks, seed),
        ],
        ignore_index=True,
    ).sort_values(["synthetic_week", "url_key"], kind="stable")

    def tidy(df: pd.DataFrame) -> pd.DataFrame:
        df = df.drop(columns=["family_id", "week_key"], errors="ignore")
        return df.assign(synthetic_week=df["synthetic_week"].astype("int64"))

    training, monitored = tidy(training), tidy(monitored)
    log.info(
        "stationary run (base %d, seed %d): training %d rows, monitored %d rows over %d weeks",
        base_seed,
        seed,
        len(training),
        len(monitored),
        n_total,
    )
    return {
        "training": training.reset_index(drop=True),
        "monitored": monitored.reset_index(drop=True),
    }


def _group_draw(
    benign: pd.DataFrame, group: str, weeks: list[int], per_week: int, seed: int
) -> pd.DataFrame:
    """`per_week` benign rows of `group` for each synthetic week, cycled without replacement."""
    pool = benign[benign["benign_group"] == group].drop(columns="benign_group")
    drawn = _benign_weeks(
        pool.reset_index(drop=True),
        [per_week] * len(weeks),
        weeks,
        np.random.default_rng([seed, 3]),
    )
    return drawn.rename(columns={"week": "synthetic_week"})


def stationary_benign(
    con, mode: str, cfg: dict, seed: int, weeks: list[int], group: str = "train"
) -> pd.DataFrame:
    """Benign rows of one domain group for the given synthetic weeks (stationary background):
    the labeled benign supply of retrains after the training weeks (design 4.7)."""
    m = cfg["modes"][mode]
    benign = con.execute(_BENIGN_ALL_SQL, ["CommonCrawl"]).df()
    out = _group_draw(benign, group, list(weeks), m["phish_per_week"] * m["benign_ratio"], seed)
    return out.drop(columns=["week_key"], errors="ignore").assign(
        synthetic_week=lambda d: d["synthetic_week"].astype("int64")
    )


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
