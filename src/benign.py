"""Benign URLs from Common Crawl index files, for a fixed panel of Tranco domains (design 2.3).

Index lookups use the static files on data.commoncrawl.org (cluster.idx + HTTP Range requests on
cdx-NNNNN.gz blocks), never the overloaded index.commoncrawl.org query API.
"""

import csv
import gzip
import json
from datetime import date
from itertools import pairwise
from pathlib import Path

import numpy as np
import pandas as pd

from src import net
from src.config import repo_path
from src.datalog import log_file
from src.log import get_logger
from src.warehouse import week_blend

log = get_logger("benign")
CDX_COLUMNS = ["surt", "file", "offset", "length"]
_URL_RE = r'"url": "((?:[^"\\]|\\.)*)"'
_STATUS_RE = r'"status": "(\d+)"'
_MIME_RE = r'"mime": "([^"]*)"'
_MIME_DETECTED_RE = r'"mime-detected": "([^"]*)"'


def raw_dir(cfg: dict, *parts: str) -> Path:
    """Path under data/raw."""
    return repo_path(cfg["paths"]["raw"]).joinpath(*parts)


def http_cache(cfg: dict) -> Path:
    """HTTP response cache (resumable downloads)."""
    return repo_path(cfg["paths"]["http_cache"])


def load_collinfo(cfg: dict) -> list[dict]:
    """Download (once) and parse Common Crawl's collinfo.json."""
    url = cfg["sources"]["cc_collinfo"]
    dest = net.download_file(url, raw_dir(cfg, "commoncrawl", "collinfo.json"), cfg)
    info = json.loads(dest.read_text(encoding="utf-8"))
    log_file(dest, url, len(info), repo_path(cfg["paths"]["data_log"]))
    return info


def crawls_in_window(collinfo: list[dict], start: date, end: date) -> pd.DataFrame:
    """Crawls whose midpoint falls in [start, end], plus the nearest crawl on each side.

    The outside neighbours let the first and last weeks blend two crawls. Columns: crawl_id, from,
    to, midpoint, in_window; sorted by midpoint.
    """
    df = pd.DataFrame(collinfo).rename(columns={"id": "crawl_id"})
    df = df.dropna(subset=["from", "to"])[["crawl_id", "from", "to"]].copy()
    df["from"] = pd.to_datetime(df["from"], utc=True)
    df["to"] = pd.to_datetime(df["to"], utc=True)
    df["midpoint"] = df["from"] + (df["to"] - df["from"]) / 2
    df = df.sort_values("midpoint").reset_index(drop=True)
    lo_ts = pd.Timestamp(start, tz="UTC")
    hi_ts = pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)
    df["in_window"] = (df["midpoint"] >= lo_ts) & (df["midpoint"] < hi_ts)
    idx = np.flatnonzero(df["in_window"].to_numpy())
    if len(idx) == 0:
        raise ValueError(f"no crawl midpoints between {start} and {end}")
    lo, hi = max(idx[0] - 1, 0), min(idx[-1] + 1, len(df) - 1)
    return df.iloc[lo : hi + 1].reset_index(drop=True)


def tranco_for_date(d: date, cfg: dict) -> pd.DataFrame:
    """Tranco top-1M list for date `d` (downloaded once, logged): columns rank, domain."""
    ymd = d.strftime("%Y%m%d")
    api = cfg["sources"]["tranco_date_api"].format(yyyymmdd=ymd)
    meta = json.loads(net.fetch(api, cfg, cache=http_cache(cfg)))
    if not meta.get("available"):
        raise RuntimeError(f"Tranco has no list for {ymd}: {meta}")
    dest = raw_dir(cfg, "tranco", f"tranco_{ymd}_{meta['list_id']}.csv")
    net.download_file(meta["download"], dest, cfg)
    df = pd.read_csv(dest, header=None, names=["rank", "domain"], dtype={"domain": str})
    log_file(dest, meta["download"], len(df), repo_path(cfg["paths"]["data_log"]))
    log.info("Tranco %s (list %s): %d domains", ymd, meta["list_id"], len(df))
    return df


def bucket_labels(buckets: list[int]) -> list[str]:
    """Rank-bucket labels such as '1-1000', '1001-10000'."""
    return [f"{lo + 1}-{hi}" for lo, hi in pairwise([0, *buckets])]


def allocate(n: int, bucket_sizes: pd.Series) -> pd.Series:
    """Split n equally across buckets; a bucket that runs out passes its share to the others."""
    if n > bucket_sizes.sum():
        raise ValueError(f"asked for {n} domains, only {bucket_sizes.sum()} available")
    alloc = pd.Series(0, index=bucket_sizes.index)
    while (remaining := n - alloc.sum()) > 0:
        open_ = alloc.index[alloc < bucket_sizes]
        share, extra = divmod(remaining, len(open_))
        want = pd.Series(share, index=open_)
        want.iloc[:extra] += 1
        alloc[open_] = np.minimum(alloc[open_] + want, bucket_sizes[open_])
    return alloc


def sample_panel(tranco: pd.DataFrame, n: int, buckets: list[int], seed: int) -> pd.DataFrame:
    """Stratified sample of `n` domains across rank buckets: columns domain, rank, bucket."""
    labels = bucket_labels(buckets)
    tr = tranco.assign(bucket=pd.cut(tranco["rank"], bins=[0, *buckets], labels=labels))
    tr = tr.dropna(subset=["bucket"])
    sizes = tr["bucket"].value_counts().reindex(labels, fill_value=0)
    alloc = allocate(n, sizes)
    rng = np.random.default_rng(seed)
    parts = [tr[tr["bucket"] == b].sample(n=int(k), random_state=rng) for b, k in alloc.items()]
    panel = pd.concat(parts).sort_values("rank").reset_index(drop=True)
    panel["bucket"] = panel["bucket"].astype(str)
    log.info("panel: %d domains, per bucket %s", len(panel), alloc.to_dict())
    return panel[["domain", "rank", "bucket"]]


def assign_groups(panel: pd.DataFrame, train_share: float, seed: int) -> pd.Series:
    """'train' or 'eval' per domain: within each bucket, the lowest seeded hashes go to train."""
    key = f"{seed:016d}"[-16:]
    h = pd.util.hash_pandas_object(panel["domain"], index=False, hash_key=key)
    order = h.groupby(panel["bucket"]).rank(method="first")
    n_bucket = panel.groupby("bucket")["domain"].transform("size")
    is_train = order <= np.round(train_share * n_bucket)
    return pd.Series(np.where(is_train, "train", "eval"), index=panel.index, name="benign_group")


def surt_prefix(domain: str) -> str:
    """SURT key prefix for a domain, e.g. 'www.Example.com' -> 'com,example)/'."""
    host = domain.strip().lower().rstrip(".")
    host = host.removeprefix("www.")
    return ",".join(reversed(host.split("."))) + ")/"


def load_cluster_idx(crawl: str, cfg: dict) -> pd.DataFrame:
    """Download (once) and parse a crawl's cluster.idx: columns surt, file, offset, length."""
    parsed = repo_path(cfg["paths"]["interim"]) / "commoncrawl" / f"{crawl}_cluster_idx.parquet"
    if parsed.exists():
        return pd.read_parquet(parsed)
    url = f"{cfg['sources']['cc_data']}/cc-index/collections/{crawl}/indexes/cluster.idx"
    dest = net.download_file(url, raw_dir(cfg, "commoncrawl", crawl, "cluster.idx"), cfg)
    df = pd.read_csv(
        dest,
        sep="\t",
        header=None,
        names=["key", "file", "offset", "length", "cluster_id"],
        dtype={"key": str, "file": str},
        quoting=csv.QUOTE_NONE,
        keep_default_na=False,
    )
    log_file(dest, url, len(df), repo_path(cfg["paths"]["data_log"]))
    df["surt"] = df["key"].str.split(" ", n=1).str[0]
    if not df["surt"].is_monotonic_increasing:
        raise ValueError(f"{crawl} cluster.idx is not sorted by SURT key")
    df = df[CDX_COLUMNS]
    parsed.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(parsed, index=False)
    log.info("%s cluster.idx: %d blocks", crawl, len(df))
    return df


def blocks_for_range(surts: np.ndarray, lo: str, hi: str) -> range:
    """Indices of index blocks that can hold keys in [lo, hi) (sorted `surts`)."""
    first = int(np.searchsorted(surts, lo, side="left"))
    last = int(np.searchsorted(surts, hi, side="left"))
    return range(max(first - 1, 0), max(last, first))


def blocks_for_prefix(surts: np.ndarray, prefix: str) -> range:
    """Indices of index blocks that can hold keys starting with `prefix` (sorted `surts`)."""
    return blocks_for_range(surts, prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1))


def surt_root(domain: str) -> str:
    """SURT host of a domain without the closing bracket, e.g. 'example.com' -> 'com,example'."""
    return surt_prefix(domain)[:-2]


def host_range(domain: str, include_subdomains: bool) -> tuple[str, str]:
    """SURT key range for a domain's host, optionally with all its subdomains.

    Keys of `com,example` sort as `com,example)/...` (the host) then `com,example,sub)/...`
    (subdomains); ')' < ',' and nothing a hostname can hold sorts between them, while a different
    domain such as `example-shop.com` (`com,example-shop)`) sorts at or after `com,example-`.
    """
    root = surt_root(domain)
    return (root + ")", root + "-") if include_subdomains else (root + ")/", root + ")0")


def plan_blocks(
    domains: pd.Series,
    cluster_idx: pd.DataFrame,
    max_blocks: int,
    seed: int,
    include_subdomains: bool = False,
) -> pd.DataFrame:
    """Blocks to fetch per domain: columns domain, root (SURT host), block. Large domains get a
    seeded random subset of `max_blocks` of their blocks, so their URLs are not just the
    alphabetically first paths (or, with subdomains, the first subdomains)."""
    surts = cluster_idx["surt"].to_numpy(dtype=object)
    rng = np.random.default_rng(seed)
    rows = []
    for domain in domains:  # loop over domains (one index lookup each)
        blocks = np.array(blocks_for_range(surts, *host_range(domain, include_subdomains)))
        if len(blocks) > max_blocks:
            blocks = np.sort(rng.choice(blocks, size=max_blocks, replace=False))
        rows.extend((domain, surt_root(domain), int(b)) for b in blocks)
    return pd.DataFrame(rows, columns=["domain", "root", "block"])


def _fetch_block(crawl: str, row: pd.Series, cfg: dict) -> pd.Series:
    url = f"{cfg['sources']['cc_data']}/cc-index/collections/{crawl}/indexes/{row['file']}"
    rng_header = {"Range": f"bytes={row['offset']}-{row['offset'] + row['length'] - 1}"}
    body = net.fetch(url, cfg, cache=http_cache(cfg), headers=rng_header)
    return pd.Series(gzip.decompress(body).decode("utf-8", "replace").splitlines(), dtype=str)


def _split_cdx(lines: pd.Series) -> pd.DataFrame:
    """CDX lines -> surt, timestamp, payload (JSON), host (SURT host, e.g. 'com,example,blog')."""
    parts = lines.str.split(" ", n=2, expand=True).reindex(columns=[0, 1, 2])
    parts.columns = ["surt", "timestamp", "payload"]
    parts["host"] = parts["surt"].str.split(")", n=1).str[0]
    return parts


def host_matches(host: pd.Series, root: pd.Series, include_subdomains: bool) -> np.ndarray:
    """Per row: the line's SURT host is the domain's host (or optionally one of its subdomains)."""
    if not include_subdomains:
        return (host == root).to_numpy()
    a = (host + ",").to_numpy(dtype=str)
    b = (root + ",").to_numpy(dtype=str)
    return np.strings.startswith(a, b)


def _select(cand: pd.DataFrame, cap: int, seed: int) -> pd.DataFrame:
    """Keep up to `cap` URLs per domain: non-root URLs first, random order within each kind."""
    rng = np.random.default_rng(seed)
    cand = cand.assign(_r=rng.random(len(cand)))
    cand = cand.sort_values(["domain", "non_root", "_r"], ascending=[True, False, True])
    return cand.groupby("domain", sort=False).head(cap).drop(columns="_r")


def cc_urls_from_index(
    crawl: str, domains: pd.Series, cluster_idx: pd.DataFrame, cfg: dict, seed: int
) -> pd.DataFrame:
    """Benign URLs for `domains` in one crawl, via Range requests on index blocks (cached).

    Keeps captures with status 200 and HTML mime (detected mime when present), one row per SURT
    key, then up to `urls_per_domain` per domain. Columns: crawl_id, domain, surt, url, timestamp,
    non_root, n_candidates (distinct HTML pages found before the cap).
    """
    b = cfg["benign"]
    subs = b.get("include_subdomains", False)
    plan = plan_blocks(domains, cluster_idx, b["max_blocks_per_domain"], seed, subs)
    ids = plan["block"].unique()
    blocks = cluster_idx.iloc[ids].assign(block=ids)
    fetched = [
        _split_cdx(_fetch_block(crawl, row, cfg)).assign(block=row["block"])
        for _, row in blocks.iterrows()
    ]
    lines = (
        pd.concat(fetched, ignore_index=True) if fetched else _split_cdx(pd.Series([], dtype=str))
    )
    joined = plan.merge(lines, on="block")
    joined = joined[host_matches(joined["host"], joined["root"], subs)]
    log.info(
        "%s: %d domains, %d blocks, %d domain lines", crawl, len(domains), len(ids), len(joined)
    )

    payload = joined["payload"].fillna("")
    mime = payload.str.extract(_MIME_DETECTED_RE)[0].fillna(payload.str.extract(_MIME_RE)[0])
    cand = pd.DataFrame(
        {
            "domain": joined["domain"].to_numpy(),
            "surt": joined["surt"].to_numpy(),
            "timestamp": joined["timestamp"].to_numpy(),
            "url": payload.str.extract(_URL_RE)[0].to_numpy(),
            "status": payload.str.extract(_STATUS_RE)[0].to_numpy(),
            "mime": mime.to_numpy(),
        }
    )
    keep = (cand["status"] == "200") & (cand["mime"] == "text/html") & cand["url"].notna()
    log.info("%s: kept %d of %d captures (status 200, text/html)", crawl, keep.sum(), len(cand))
    cand = cand[keep].drop_duplicates(subset=["domain", "surt"])
    escaped = cand["url"].str.contains("\\", regex=False)
    cand.loc[escaped, "url"] = cand.loc[escaped, "url"].map(lambda u: json.loads(f'"{u}"'))
    cand["non_root"] = cand["surt"].str.split(")", n=1).str[1] != "/"
    cand["n_candidates"] = cand.groupby("domain")["surt"].transform("size")
    out = _select(cand, b["urls_per_domain"], seed)
    out.insert(0, "crawl_id", crawl)
    log.info("%s: %d URLs for %d domains after cap", crawl, len(out), out["domain"].nunique())
    return out[["crawl_id", "domain", "surt", "url", "timestamp", "non_root", "n_candidates"]]


def fetch_pool(
    crawl_ids: list[str], panel: pd.DataFrame, cfg: dict, seed: int, out_dir: str | Path
) -> pd.DataFrame:
    """Fetch the panel's URLs crawl by crawl (oldest first), one parquet per crawl; resumable.

    With `benign.prune_unfound`, crawls after the first query only domains that had URLs in an
    earlier crawl. Returns one summary row per crawl: crawl_id, domains_queried, domains_found,
    urls.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    prune = cfg["benign"]["prune_unfound"]
    found: set[str] = set()
    rows = []
    for i, crawl in enumerate(crawl_ids):
        queried = panel["domain"]
        if prune and i > 0:
            queried = queried[queried.isin(found)]
        path = out_dir / f"{crawl}.parquet"
        if path.exists():
            urls = pd.read_parquet(path)
        else:
            urls = cc_urls_from_index(crawl, queried, load_cluster_idx(crawl, cfg), cfg, seed)
            tmp = path.with_suffix(".parquet.tmp")
            urls.to_parquet(tmp, index=False)
            tmp.replace(path)
        found |= set(urls["domain"])
        row = {
            "crawl_id": crawl,
            "domains_queried": int(len(queried)),
            "domains_found": int(urls["domain"].nunique()),
            "urls": int(len(urls)),
        }
        rows.append(row)
        log.info("%s (%d/%d): %s", crawl, i + 1, len(crawl_ids), row)
    return pd.DataFrame(rows)


BENIGN_COLUMNS = ["url", "domain", "crawl_id", "crawl_midpoint", "benign_group", "bucket"]


def load_benign_pool(cfg: dict) -> pd.DataFrame:
    """Benign rows for the configured `benign.source` (one fixed panel per source).

    "feasibility": the step 1 sample (`verify.feasibility_domains` x the first
    `verify.feasibility_crawls` crawls). "panel": every crawl `fetch_pool` has finished (a crawl's
    parquet appears only when complete). Columns: `BENIGN_COLUMNS`.
    """
    b, interim = cfg["benign"], repo_path(cfg["paths"]["interim"])
    crawls = crawls_in_window(load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"])
    if b["source"] == "feasibility":
        tranco = tranco_for_date(b["panel_tranco_date"], cfg)
        v = cfg["verify"]
        panel = sample_panel(tranco, v["feasibility_domains"], b["rank_buckets"], cfg["seed"])
        panel["benign_group"] = assign_groups(panel, b["train_domain_share"], cfg["seed"])
        folder, wanted = interim / "feasibility", crawls.head(v["feasibility_crawls"])
    elif b["source"] == "panel":
        panel = pd.read_parquet(interim / "benign" / "panel.parquet")
        folder, wanted = interim / "benign" / "urls", crawls
    else:
        raise ValueError(f"benign.source must be 'feasibility' or 'panel', got {b['source']!r}")
    present = wanted[[(folder / f"{c}.parquet").exists() for c in wanted["crawl_id"]]]
    if present.empty:
        raise FileNotFoundError(f"no finished crawl files in {folder}")
    urls = pd.concat([pd.read_parquet(folder / f"{c}.parquet") for c in present["crawl_id"]])
    if b["source"] == "panel" and b["prune_unfound"]:
        urls = _prune_to_first_crawl(urls, crawls["crawl_id"].iloc[0])
    out = urls.merge(panel[["domain", "bucket", "benign_group"]], on="domain", how="inner").merge(
        present[["crawl_id", "midpoint"]].rename(columns={"midpoint": "crawl_midpoint"}),
        on="crawl_id",
    )
    log.info(
        "benign source %s: %d URLs, %d domains, %d of %d crawls",
        b["source"],
        len(out),
        out["domain"].nunique(),
        len(present),
        len(crawls),
    )
    return out[BENIGN_COLUMNS].reset_index(drop=True)


def _prune_to_first_crawl(urls: pd.DataFrame, first: str) -> pd.DataFrame:
    """Keep domains found in the first fetched crawl (the window's oldest; `spread_order` starts
    there), as `fetch_pool` does with `prune_unfound`. Applied on load too, so a crawl fetched
    without pruning on another machine gives the same panel."""
    found = urls.loc[urls["crawl_id"] == first, "domain"].unique()
    if len(found) == 0:
        log.warning("prune_unfound: first crawl %s not present, nothing pruned", first)
        return urls
    keep = urls["domain"].isin(found)
    dropped = urls[~keep]
    for crawl, part in dropped.groupby("crawl_id"):
        log.info(
            "prune_unfound: %s dropped %d URLs of %d domains not found in %s",
            crawl,
            len(part),
            part["domain"].nunique(),
            first,
        )
    log.info("prune_unfound: kept %d of %d URLs", int(keep.sum()), len(urls))
    return urls[keep]


def benign_provenance(pool: pd.DataFrame, cfg: dict) -> dict:
    """What a result's benign side rests on. `status` is "final" only when `source` is the panel
    and all `benign.planned_crawls` planned crawls are present; otherwise "provisional"."""
    window = crawls_in_window(load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"])
    n_window = len(window)
    planned = window["crawl_id"].iloc[spread_order(n_window, cfg["benign"]["planned_crawls"])]
    planned = set(planned.iloc[: cfg["benign"]["planned_crawls"]])
    crawls = sorted(pool["crawl_id"].unique())
    complete = cfg["benign"]["source"] == "panel" and planned <= set(crawls)
    return {
        "source": cfg["benign"]["source"],
        "status": "final" if complete else "provisional",
        "crawls": crawls,
        "n_crawls": len(crawls),
        "n_crawls_window": n_window,
        "planned_missing": sorted(planned - set(crawls)),
        "midpoint_span": [
            str(pool["crawl_midpoint"].min().date()),
            str(pool["crawl_midpoint"].max().date()),
        ],
        "urls": int(len(pool)),
        "domains": int(pool["domain"].nunique()),
        "eval_urls": int((pool["benign_group"] == "eval").sum()),
        "train_urls": int((pool["benign_group"] == "train").sum()),
    }


def spread_order(n_crawls: int, n_planned: int) -> list[int]:
    """Indices of `n_planned` evenly spaced crawls (first and last included), ordered coarse to
    fine (ends, middle, quarters, ...), so any prefix covers the whole window. Then every other
    crawl in date order, for when time allows."""
    picks = sorted(set(np.rint(np.linspace(0, n_crawls - 1, n_planned)).astype(int).tolist()))
    order, queue = [picks[0], picks[-1]], [(picks[0], picks[-1])]
    while queue:
        lo, hi = queue.pop(0)
        inner = [p for p in picks if lo < p < hi]
        if inner:
            mid = min(inner, key=lambda p: abs(p - (lo + hi) / 2))
            order.append(mid)
            queue += [(lo, mid), (mid, hi)]
    return order + [i for i in range(n_crawls) if i not in set(order)]


def reuse_projection(pool: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Projected benign reuse per mode and background from the eval-group URLs in `pool`.

    Stationary: (reference + monitored weeks) x benign per week / all eval URLs. Chronological:
    for each crawl, the blend-weighted benign demand of the weeks after the first training window /
    that crawl's eval URLs; the worst crawl is reported. Values below 1 are shown as 1.
    """
    lay = cfg["layout"]
    ev = pool[pool["benign_group"] == "eval"]
    per_crawl = ev.groupby("crawl_id").size()
    weeks = week_blend(cfg, pool[["crawl_id", "crawl_midpoint"]].drop_duplicates())
    weeks = weeks.iloc[lay["train_weeks"] :]
    rows = []
    for mode, m in cfg["modes"].items():
        for background in ("stationary", "chronological"):
            key = (
                "chronological_phish_per_week"
                if background == "chronological"
                else "phish_per_week"
            )
            phish = m.get(key, m["phish_per_week"])
            bpw = phish * m["benign_ratio"]
            if background == "stationary":
                reuse = (lay["ref_weeks"] + lay["monitor_weeks"]) * bpw / max(len(ev), 1)
            else:
                w = weeks["blend_weight_a"]
                demand = (
                    (w * bpw)
                    .groupby(weeks["crawl_a"])
                    .sum()
                    .add(((1 - w) * bpw).groupby(weeks["crawl_b"]).sum(), fill_value=0)
                )
                reuse = float((demand / per_crawl.reindex(demand.index)).max())
            rows.append(
                {
                    "mode": mode,
                    "background": background,
                    "phish_per_week": phish,
                    "benign_per_week": bpw,
                    "reuse": round(max(1.0, reuse), 2),
                }
            )
    return pd.DataFrame(rows)


def part_crawls(cfg: dict, part: int) -> list[str]:
    """Crawls one machine fetches for `benign.fetch_parts[part]`, in order.

    Every part starts with the first planned crawl: part 1 fetches it; parts 2 and 3 only reread its
    finished file, which gives them the domains to look up (later crawls query only domains found
    earlier, so splitting the crawls changes nothing in the results).
    """
    parts = {int(k): v for k, v in cfg["benign"]["fetch_parts"].items()}
    if part not in parts:
        raise ValueError(f"part must be one of {sorted(parts)}, got {part}")
    first = parts[1][0]
    return [first] + [c for c in parts[part] if c != first]


def chosen_crawls(cfg: dict, crawl_ids: list[str]) -> list[str]:
    """Crawls one machine fetches when given by name (a share moved between machines), in order.

    Like `part_crawls`, the list starts with the first planned crawl (only reread when its file
    exists), so the chosen crawls look up the same domains as in any part.
    """
    planned = [c for v in cfg["benign"]["fetch_parts"].values() for c in v]
    unknown = [c for c in crawl_ids if c not in planned]
    if unknown:
        raise ValueError(f"not a planned crawl: {unknown}; planned: {planned}")
    first = part_crawls(cfg, 1)[0]
    return [first] + [c for c in dict.fromkeys(crawl_ids) if c != first]
