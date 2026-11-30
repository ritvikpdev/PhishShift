"""Label-free signals against a reference (design 4.3). Inputs pass through `drop_labels`."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.spatial.distance import jensenshannon

from src.features import HashedNgrams
from src.models import TrainedModel, score
from src.streams import drop_labels


@dataclass
class Reference:
    """What signals compare against: fitted on the anchor (unlabeled monitored training weeks)."""

    cfg: dict
    model: TrainedModel
    strong_rules: object
    hasher: HashedNgrams
    ngram_dist: np.ndarray
    score_mean: float

    @classmethod
    def fit(
        cls, anchor: pd.DataFrame, model: TrainedModel, strong_rules: object, cfg: dict
    ) -> Reference:
        """Fit on `anchor`, which must not carry a label column."""
        if "label" in anchor.columns:
            raise ValueError("anchor must be unlabeled: pass it through streams.drop_labels")
        anchor = drop_labels(anchor)
        sig = cfg["signals"]
        n = sig["ngram_n"]
        hasher = HashedNgrams(cfg["features"]["hash_features"], (n, n), use_idf=False)
        return cls(
            cfg=cfg,
            model=model,
            strong_rules=strong_rules,
            hasher=hasher,
            ngram_dist=_ngram_dist(hasher, anchor["url"]),
            score_mean=float(score(model, anchor).mean()),
        )


def _ngram_dist(hasher: HashedNgrams, urls: pd.Series) -> np.ndarray:
    counts = np.asarray(hasher.transform(urls).sum(axis=0)).ravel()
    return counts / counts.sum() if counts.sum() > 0 else counts


def novelty(ref: Reference, df: pd.DataFrame) -> np.ndarray:
    """1 - max cosine similarity to the anchor centroids. Built in step 8."""
    raise NotImplementedError("design step 8")


def signals(
    ref: Reference, stream: pd.DataFrame, slice_name: str, reference: str
) -> dict[str, float]:
    """Signals for one week. Skeleton: S1, B1, B2 on the whole stream against the anchor.

    The stream is cut down to `streams.UNLABELED_COLUMNS` first, so no label can be read.
    """
    if slice_name != "whole" or reference != "anchor":
        raise NotImplementedError("slices, the recent reference and S2-S4, D1, E1 arrive in step 8")
    stream = drop_labels(stream)
    s = score(ref.model, stream)
    lo, hi = ref.cfg["signals"]["uncertainty_band"]
    return {
        "s1": float(
            jensenshannon(ref.ngram_dist, _ngram_dist(ref.hasher, stream["url"]), base=2) ** 2
        ),
        "b1": float(np.mean((s >= lo) & (s <= hi))),
        "b2": float(abs(s.mean() - ref.score_mean)),
    }
