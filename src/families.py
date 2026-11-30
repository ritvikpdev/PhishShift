"""Attack families: clusters of phishing URLs per block, linked over time (design 4.2)."""

from dataclasses import dataclass


@dataclass
class FamilyModel:
    """Fitted k-means families for one block. Fields arrive in step 7."""


def fit_families(X, k_grid, seed, sample) -> FamilyModel:
    """MiniBatchKMeans with k chosen by silhouette. Built in step 7."""
    raise NotImplementedError("design step 7")


def link_blocks(C_t, C_t1, thr):  # noqa: N803 (matrix names from the design)
    """Link centroids of consecutive blocks by cosine >= thr. Built in step 7."""
    raise NotImplementedError("design step 7")


def bootstrap_ari(X, k, n, seed):  # noqa: N803
    """Bootstrap adjusted Rand index of the clustering. Built in step 7."""
    raise NotImplementedError("design step 7")
