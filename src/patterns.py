"""Itemsets, focused rules and emerging patterns over URL transactions (design 4.2, 4.6)."""

import numpy as np
import pandas as pd
from mlxtend.frequent_patterns import fpgrowth
from scipy import sparse
from scipy.stats import chi2

from src.log import get_logger

log = get_logger("patterns")


def _one_hot(tx: list[frozenset], items: list[str] | None = None) -> tuple[sparse.csc_matrix, list]:
    """Boolean CSC matrix (transactions x items) and its item list."""
    if items is None:
        items = sorted(set().union(*tx)) if tx else []
    col = {it: j for j, it in enumerate(items)}
    rows = np.repeat(np.arange(len(tx)), [len(t) for t in tx])
    cols = np.fromiter((col.get(i, -1) for t in tx for i in t), dtype=np.int64, count=len(rows))
    keep = cols >= 0
    data = np.ones(int(keep.sum()), dtype=bool)
    m = sparse.csc_matrix((data, (rows[keep], cols[keep])), shape=(len(tx), len(items)))
    return m, items


def mine_itemsets(tx: list[frozenset], min_support: float, max_len: int) -> pd.DataFrame:
    """Frequent itemsets (FP-Growth): columns support, itemsets (frozenset)."""
    m, items = _one_hot(tx)
    if not items:
        return pd.DataFrame({"support": [], "itemsets": []})
    onehot = pd.DataFrame.sparse.from_spmatrix(m, columns=items)
    return fpgrowth(onehot, min_support=min_support, max_len=max_len, use_colnames=True)


def _support_counts(m: sparse.csc_matrix, items: list[str], itemsets: pd.Series) -> np.ndarray:
    """Rows containing every item of each itemset (loop over itemsets, not rows)."""
    col = {it: j for j, it in enumerate(items)}
    out = np.zeros(len(itemsets), dtype=np.int64)
    for k, s in enumerate(itemsets):
        idx = [col[i] for i in s if i in col]
        if len(idx) < len(s):
            continue  # an item never occurs here
        hits = np.asarray(m[:, idx].sum(axis=1)).ravel()
        out[k] = int((hits == len(idx)).sum())
    return out


def g2_test(a: np.ndarray, n_a: int, b: np.ndarray, n_b: int) -> tuple[np.ndarray, np.ndarray]:
    """G2 (log-likelihood ratio) and p-value (chi-square, df 1) for counts a of n_a vs b of n_b."""
    obs = np.stack([a, n_a - a, b, n_b - b], axis=1).astype(float)
    col = np.stack([a + b, (n_a - a) + (n_b - b)], axis=1).astype(float)
    exp = np.stack([col[:, 0] * n_a, col[:, 1] * n_a, col[:, 0] * n_b, col[:, 1] * n_b], axis=1) / (
        n_a + n_b
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        terms = np.where(obs > 0, obs * np.log(obs / exp), 0.0)
    g2 = 2 * terms.sum(axis=1)
    return g2, chi2.sf(g2, df=1)


def emerging_patterns(
    tx_ref: list[frozenset],
    tx_now: list[frozenset],
    min_support: float,
    min_count: int,
    min_growth: float,
    max_len: int,
) -> pd.DataFrame:
    """Itemsets that grew from the reference to now (unlabeled).

    growth = supp_now / max(supp_ref, 1 / N_ref); keeps growth >= min_growth, supp_now >=
    min_support and at least min_count rows now. Columns: itemsets, count_now, supp_now, count_ref,
    supp_ref, growth, g2, p_value.
    """
    cols = ["itemsets", "count_now", "supp_now", "count_ref", "supp_ref", "growth", "g2", "p_value"]
    now = mine_itemsets(tx_now, min_support, max_len)
    if now.empty or not tx_ref:
        return pd.DataFrame(columns=cols)
    m_ref, items_ref = _one_hot(tx_ref)
    n_now, n_ref = len(tx_now), len(tx_ref)
    count_ref = _support_counts(m_ref, items_ref, now["itemsets"])
    out = pd.DataFrame(
        {
            "itemsets": now["itemsets"].to_numpy(),
            "count_now": np.rint(now["support"].to_numpy() * n_now).astype(np.int64),
            "supp_now": now["support"].to_numpy(),
            "count_ref": count_ref,
            "supp_ref": count_ref / n_ref,
        }
    )
    out["growth"] = out["supp_now"] / np.maximum(out["supp_ref"], 1 / n_ref)
    out = out[(out["growth"] >= min_growth) & (out["count_now"] >= min_count)].copy()
    out["g2"], out["p_value"] = g2_test(
        out["count_now"].to_numpy(), n_now, out["count_ref"].to_numpy(), n_ref
    )
    log.info("emerging patterns: %d itemsets now, %d pass growth and count", len(now), len(out))
    return out[cols].sort_values("growth", ascending=False).reset_index(drop=True)


def focused_rules(tx, labels, min_class_support, max_len):
    """Rules A => LABEL with class-conditional support. Built in step 7."""
    raise NotImplementedError("design step 7")


def strong_rules(rules, conf, g2):
    """Rules with confidence >= conf and G2 >= g2. Built in step 7."""
    raise NotImplementedError("design step 7")


def matches_any(tx, antecedents) -> np.ndarray:
    """Whether each transaction contains any antecedent. Built in step 7."""
    raise NotImplementedError("design step 7")
