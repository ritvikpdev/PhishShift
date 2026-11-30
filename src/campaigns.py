"""Phishing campaigns: near-duplicate groups locked to their earliest week (design 2.2)."""

import pandas as pd

from src.log import get_logger
from src.timeline import assign_week

log = get_logger("campaigns")


def campaign_groups(
    urls: pd.Series, shingle: int, threshold: float, num_perm: int, seed: int
) -> pd.Series:
    """Campaign id per URL.

    Skeleton body: exact duplicates only (one campaign per distinct URL). Step 3 replaces it with
    MinHash + LSH near-duplicate grouping; parameters are already in the signature.
    """
    codes, _ = pd.factorize(urls)
    return pd.Series(codes, index=urls.index, name="campaign")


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
