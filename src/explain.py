"""Explanation: significant emerging patterns and themes (design 4.6)."""

import numpy as np
import pandas as pd

from src.patterns import _one_hot


def significant_patterns(ep: pd.DataFrame, q: float) -> pd.DataFrame:
    """Patterns passing Benjamini-Hochberg at level `q` on `p_value`."""
    if ep.empty:
        return ep
    p = ep["p_value"].to_numpy()
    order = np.argsort(p)
    ranked = p[order] * len(p) / np.arange(1, len(p) + 1)
    passed = np.zeros(len(p), dtype=bool)
    below = np.flatnonzero(ranked <= q)
    if len(below):
        passed[order[: below.max() + 1]] = True
    return ep[passed].reset_index(drop=True)


def pattern_rows(ep: pd.DataFrame, tx_now: list[frozenset]) -> list[np.ndarray]:
    """Row indices (into `tx_now`) supporting each pattern of `ep`."""
    m, items = _one_hot(tx_now)
    col = {it: j for j, it in enumerate(items)}
    out = []
    for s in ep["itemsets"]:  # loop over patterns
        idx = [col[i] for i in s if i in col]
        if len(idx) < len(s):
            out.append(np.array([], dtype=int))
            continue
        out.append(np.flatnonzero(np.asarray(m[:, idx].sum(axis=1)).ravel() == len(idx)))
    return out


def group_themes(
    ep: pd.DataFrame, tx_now: list[frozenset], jaccard: float, examples: int
) -> pd.DataFrame:
    """Merge patterns whose supporting row sets overlap (Jaccard >= `jaccard`) into themes.

    Columns: theme_id, items (union of the patterns' items), n_patterns, rows (supporting row
    indices into `tx_now`), share (of all rows), example_rows (up to `examples` row indices; the
    caller turns them into defanged URLs).
    """
    cols = ["theme_id", "items", "n_patterns", "rows", "share", "example_rows"]
    if ep.empty or not tx_now:
        return pd.DataFrame(columns=cols)
    rows = pattern_rows(ep, tx_now)
    sets = [set(r.tolist()) for r in rows]
    parent = list(range(len(sets)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(sets)):  # loop over pattern pairs (patterns are few after FDR)
        for j in range(i + 1, len(sets)):
            union = len(sets[i] | sets[j])
            if union and len(sets[i] & sets[j]) / union >= jaccard:
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(sets)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for t, members in enumerate(
        sorted(groups.values(), key=lambda g: -len(set().union(*(sets[i] for i in g))))
    ):
        supp = np.array(sorted(set().union(*(sets[i] for i in members))), dtype=int)
        out.append(
            {
                "theme_id": t,
                "items": sorted(set().union(*(ep["itemsets"].iloc[i] for i in members))),
                "n_patterns": len(members),
                "rows": supp,
                "share": len(supp) / len(tx_now),
                "example_rows": supp[:examples],
            }
        )
    return pd.DataFrame(out, columns=cols)


def family_signature(
    tx_donors: list[frozenset], tx_anchor: list[frozenset], n_items: int
) -> list[str]:
    """The `n_items` single items whose support grows most from the anchor to the donor URLs
    (growth = donor support / max(anchor support, 1 / N_anchor)); evaluation only."""

    def support(tx: list[frozenset]) -> pd.Series:
        return pd.Series([i for t in tx for i in t]).value_counts() / max(len(tx), 1)

    d, a = support(tx_donors), support(tx_anchor)
    growth = d / np.maximum(a.reindex(d.index).fillna(0.0), 1 / max(len(tx_anchor), 1))
    return list(growth.sort_values(ascending=False).head(n_items).index)


def theme_recovered(
    themes: pd.DataFrame, signature: list[str], injected_mask: np.ndarray, min_precision: float
) -> bool:
    """True if some theme holds a signature item and at least `min_precision` of its supporting
    rows are injected (`injected_mask` is aligned with the rows the themes index)."""
    mask = np.asarray(injected_mask, dtype=bool)
    for t in themes.itertuples():
        if set(t.items) & set(signature) and len(t.rows) and mask[t.rows].mean() >= min_precision:
            return True
    return False
