"""Attack families: k-means clusters of phishing URLs, linked across blocks (design 4.2)."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import normalize

from src.log import get_logger

log = get_logger("families")
_BATCH = 4096
_N_INIT = 3


@dataclass
class FamilyModel:
    """Chosen k-means fit: k, L2-normalised centroids, labels, silhouette per tried k."""

    k: int
    centroids: np.ndarray
    labels: np.ndarray
    silhouette: float
    silhouettes: dict = field(default_factory=dict)
    model: MiniBatchKMeans | None = None


def _kmeans(X: sparse.csr_matrix, k: int, seed: int) -> MiniBatchKMeans:  # noqa: N803
    return MiniBatchKMeans(n_clusters=k, random_state=seed, n_init=_N_INIT, batch_size=_BATCH).fit(
        X
    )


def fit_families(X: sparse.csr_matrix, k_grid: list[int], seed: int, sample: int) -> FamilyModel:  # noqa: N803
    """MiniBatchKMeans on L2-normalised rows for each k in `k_grid` (k < rows); keep the k with
    the best cosine silhouette, measured on a seeded sample of `sample` rows."""
    X = normalize(X)  # noqa: N806
    rng = np.random.default_rng(seed)
    idx = rng.choice(X.shape[0], size=min(sample, X.shape[0]), replace=False)
    best, scores = None, {}
    for k in k_grid:  # loop over candidate k
        if k >= X.shape[0]:
            continue
        km = _kmeans(X, k, seed)
        lab = km.labels_[idx]
        scores[k] = (
            float(silhouette_score(X[idx], lab, metric="cosine")) if len(set(lab)) > 1 else -1.0
        )
        if best is None or scores[k] > scores[best[0]]:
            best = (k, km)
    if best is None:
        raise ValueError("no k in k_grid is smaller than the number of rows")
    k, km = best
    return FamilyModel(
        k=k,
        centroids=normalize(km.cluster_centers_),
        labels=km.labels_,
        silhouette=scores[k],
        silhouettes=scores,
        model=km,
    )


def link_blocks(C_t: np.ndarray, C_t1: np.ndarray, thr: float) -> pd.DataFrame:  # noqa: N803
    """Family links between consecutive blocks: cosine(centroid_t, centroid_t+1) >= `thr`."""
    sims = normalize(C_t) @ normalize(C_t1).T
    i, j = np.nonzero(sims >= thr)
    return pd.DataFrame({"family_t": i, "family_t1": j, "cosine": sims[i, j]})


def bootstrap_ari(X: sparse.csr_matrix, k: int, n: int, seed: int) -> tuple[float, float]:  # noqa: N803
    """Stability: mean and sd of the adjusted Rand index between the full-data clustering and
    clusterings refitted on `n` bootstrap samples (each scored on all rows)."""
    X = normalize(X)  # noqa: N806
    ref = _kmeans(X, k, seed).labels_
    rng = np.random.default_rng(seed)
    aris = []
    for b in range(n):  # loop over bootstrap fits
        pick = rng.integers(0, X.shape[0], X.shape[0])
        km = _kmeans(X[pick], k, seed + b + 1)
        aris.append(adjusted_rand_score(ref, km.predict(X)))
    return float(np.mean(aris)), float(np.std(aris))
