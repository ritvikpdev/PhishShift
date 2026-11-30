"""Phishing campaigns: near-duplicate groups locked to their earliest week (design 2.2).

MinHash signatures are computed in bulk with NumPy (char k-gram ids, multiply-shift hashing), LSH
bands propose candidate pairs, and a pair becomes an edge only if its estimated Jaccard (share of
equal signature slots) reaches the threshold. Connected components are campaigns.
"""

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.csgraph import connected_components

from src.log import get_logger
from src.timeline import assign_week

log = get_logger("campaigns")
_CHUNK_SHINGLES = 200_000  # memory bound for one hashing chunk (shingles x permutations)


def shingle_ids(urls: pd.Series, k: int) -> tuple[np.ndarray, np.ndarray]:
    """(ids, owner): every k-byte window of every URL as an integer id, and its URL's position.

    URLs shorter than k contribute one id for the whole string. Windows never cross URLs.
    """
    raw = [u.encode("utf-8", "replace") for u in urls]
    lengths = np.fromiter((len(b) for b in raw), dtype=np.int64, count=len(raw))
    buf = np.frombuffer(b"".join(raw), dtype=np.uint8).astype(np.uint64)
    starts = np.concatenate([[0], np.cumsum(lengths)[:-1]])
    n_win = np.maximum(lengths - k + 1, 1)
    owner = np.repeat(np.arange(len(raw)), n_win)
    offset = np.arange(n_win.sum()) - np.repeat(np.cumsum(n_win) - n_win, n_win)
    pos = np.repeat(starts, n_win) + offset
    ids = np.zeros(len(pos), dtype=np.uint64)
    for j in range(k):  # loop over the k bytes of a window, not over rows
        idx = pos + j
        valid = idx < np.repeat(starts + lengths, n_win)
        byte = np.where(valid, buf[np.minimum(idx, max(len(buf) - 1, 0))], 0) if len(buf) else 0
        ids = (ids << np.uint64(8)) | np.asarray(byte, dtype=np.uint64)
    return ids, owner


def minhash_signatures(urls: pd.Series, k: int, num_perm: int, seed: int) -> np.ndarray:
    """(n_urls, num_perm) uint32 MinHash signatures over char k-gram sets."""
    ids, owner = shingle_ids(urls, k)
    rng = np.random.default_rng(seed)
    a = rng.integers(1, 2**63, size=num_perm, dtype=np.uint64) | np.uint64(1)
    b = rng.integers(0, 2**63, size=num_perm, dtype=np.uint64)
    sig = np.empty((len(urls), num_perm), dtype=np.uint32)
    bounds = np.searchsorted(owner, np.arange(len(urls) + 1))  # owner is sorted
    first = 0
    while first < len(urls):  # chunks of whole URLs
        last = int(np.searchsorted(bounds, bounds[first] + _CHUNK_SHINGLES, side="right")) - 1
        last = max(last, first + 1)
        lo, hi = bounds[first], bounds[last]
        with np.errstate(over="ignore"):
            h = ((ids[lo:hi, None] * a[None, :] + b[None, :]) >> np.uint64(32)).astype(np.uint32)
        sig[first:last] = np.minimum.reduceat(h, bounds[first:last] - lo, axis=0)
        first = last
    return sig


def lsh_params(threshold: float, num_perm: int) -> tuple[int, int]:
    """(bands, rows) with bands * rows <= num_perm minimising false-positive + false-negative
    area around `threshold` (the usual LSH tuning)."""
    s = np.linspace(0, 1, 1001)
    best, best_err = (1, num_perm), np.inf
    for bands in range(1, num_perm + 1):
        rows = num_perm // bands
        p = 1 - (1 - s**rows) ** bands
        err = np.trapezoid(p[s < threshold], s[s < threshold]) + np.trapezoid(
            1 - p[s >= threshold], s[s >= threshold]
        )
        if err < best_err:
            best, best_err = (bands, rows), err
    return best


def _candidate_pairs(sig: np.ndarray, bands: int, rows: int) -> np.ndarray:
    """Pairs sharing a band: within each bucket, each member to the first and to the next."""
    pairs = []
    for band in range(bands):  # loop over bands
        block = np.ascontiguousarray(sig[:, band * rows : (band + 1) * rows])
        _, bucket = np.unique(
            block.view(np.dtype((np.void, block.dtype.itemsize * rows))).ravel(),
            return_inverse=True,
        )
        order = np.argsort(bucket, kind="stable")
        sb = bucket[order]
        same_next = sb[1:] == sb[:-1]
        chain = np.stack([order[:-1][same_next], order[1:][same_next]], axis=1)
        head = order[np.searchsorted(sb, sb)]  # first member of each element's bucket
        star = np.stack([head, order], axis=1)[head != order]
        pairs.extend([chain, star])
    if not pairs:
        return np.empty((0, 2), dtype=np.int64)
    p = np.concatenate(pairs)
    p.sort(axis=1)
    return np.unique(p, axis=0)


def campaign_groups(
    urls: pd.Series, shingle: int, threshold: float, num_perm: int, seed: int
) -> pd.Series:
    """Campaign id per URL: connected components of near-duplicate pairs (MinHash + LSH).

    A candidate pair is kept only if its estimated Jaccard is at least `threshold`.
    """
    urls = urls.reset_index(drop=True)
    n = len(urls)
    if n == 0:
        return pd.Series([], dtype="int64", name="campaign")
    sig = minhash_signatures(urls, shingle, num_perm, seed)
    bands, rows = lsh_params(threshold, num_perm)
    cand = _candidate_pairs(sig, bands, rows)
    est = np.empty(len(cand))
    for lo in range(0, len(cand), _CHUNK_SHINGLES):  # chunks of pairs
        c = cand[lo : lo + _CHUNK_SHINGLES]
        est[lo : lo + len(c)] = (sig[c[:, 0]] == sig[c[:, 1]]).mean(axis=1)
    edges = cand[est >= threshold]
    graph = sparse.coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n))
    n_comp, labels = connected_components(graph, directed=False)
    log.info(
        "campaigns: %d URLs, LSH %d bands x %d rows, %d candidate pairs, %d verified, %d campaigns",
        n,
        bands,
        rows,
        len(cand),
        len(edges),
        n_comp,
    )
    return pd.Series(labels, name="campaign")


def lock_to_earliest(df: pd.DataFrame) -> pd.DataFrame:
    """Set every row's `week_key` to its campaign's earliest week (from `first_seen`).

    Adds `weeks_spanned`: distinct weeks the campaign's URLs were first seen in, before locking.
    """
    own_week = assign_week(df["first_seen"])
    g = own_week.groupby(df["campaign"])
    out = df.assign(
        week_key=g.transform("min").to_numpy(), weeks_spanned=g.transform("nunique").to_numpy()
    )
    moved = (out["week_key"] != own_week).sum()
    log.info("lock to earliest week: %d rows, %d moved to an earlier week", len(out), moved)
    return out


def campaign_report(df: pd.DataFrame, top_n: int) -> pd.DataFrame:
    """Largest campaigns: campaign, size, share of all URLs, weeks_spanned (before locking)."""
    size = df.groupby("campaign").size().rename("size")
    spanned = df.groupby("campaign")["weeks_spanned"].max()
    rep = pd.concat([size, spanned], axis=1).reset_index()
    rep["share"] = rep["size"] / len(df)
    return rep.sort_values("size", ascending=False).head(top_n).reset_index(drop=True)
