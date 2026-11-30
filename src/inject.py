"""Drift injection (design 4.8)."""

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.cluster import MiniBatchKMeans
from sklearn.preprocessing import normalize

from src.features import HashedNgrams
from src.log import get_logger

log = get_logger("inject")


def family_matrix(urls: pd.Series, cfg_features: dict) -> sparse.csr_matrix:
    """L2-normalised hashed char n-gram TF-IDF of `urls` (IDF fitted on these URLs)."""
    h = HashedNgrams(
        cfg_features["hash_features"], tuple(cfg_features["char_ngrams"]), use_idf=True
    )
    return normalize(h.fit(urls).transform(urls))


def global_families(phish: pd.DataFrame, k: int, seed: int, cfg_features: dict) -> pd.Series:
    """Family id per phishing URL: MiniBatchKMeans with `k` clusters over all phishing URLs."""
    X = family_matrix(phish["url"], cfg_features)  # noqa: N806
    km = MiniBatchKMeans(n_clusters=k, random_state=seed, n_init=3, batch_size=4096).fit(X)
    log.info("global families: %d URLs, k=%d", len(phish), k)
    return pd.Series(km.labels_, index=phish.index, name="family_id")


def pick_families(
    fam: pd.Series, weeks: pd.Series, n: int, min_size: int, seed: int, max_share: float = 1.0
) -> list[int]:
    """`n` families chosen at random (seeded) among those with at least `min_size` URLs and at
    most `max_share` of all URLs (a catch-all cluster is not an attack family).

    `weeks` (week per URL) is used for the log only: how many weeks each picked family spans.
    """
    sizes = fam.value_counts()
    ok = (sizes >= min_size) & (sizes <= max_share * len(fam))
    eligible = np.sort(sizes[ok].index.to_numpy())
    if len(eligible) < n:
        log.warning("only %d families have %d+ URLs; using all of them", len(eligible), min_size)
        return eligible.tolist()
    picked = np.sort(np.random.default_rng(seed).choice(eligible, size=n, replace=False)).tolist()
    spans = weeks.groupby(fam).nunique().reindex(picked).to_dict()
    log.info("picked families %s (weeks spanned %s)", picked, spans)
    return picked


def schedule(kind, rate, cfg) -> pd.Series:
    """Injection rate per monitored week. Built in step 10."""
    raise NotImplementedError("design step 10")


def inject(stream, donors, kind, rate, onset, cfg, seed) -> pd.DataFrame:
    """Replace phishing rows with donors (adds is_injected). Built in step 10."""
    raise NotImplementedError("design step 10")


def detection(alarms, onset, horizon) -> dict:
    """Detected, delay, censored delay, pre-onset alarms. Built in step 10."""
    raise NotImplementedError("design step 10")
