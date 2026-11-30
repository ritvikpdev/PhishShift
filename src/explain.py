"""Explanation: significant emerging patterns and themes (design 4.6)."""

import numpy as np
import pandas as pd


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


def group_themes(ep, tx_now, jaccard, examples) -> pd.DataFrame:
    """Merge patterns with overlapping URL sets into themes. Built in step 12."""
    raise NotImplementedError("design step 12")


def family_signature(tx_donors, tx_anchor, n_items) -> list[str]:
    """Top items of an injected family by growth over the anchor. Built in step 12."""
    raise NotImplementedError("design step 12")


def theme_recovered(themes, signature, injected_mask, min_precision) -> bool:
    """Whether a theme recovers the injected family. Built in step 12."""
    raise NotImplementedError("design step 12")
