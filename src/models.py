"""Classifiers, calibration and the fixed threshold (design 4.1)."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from src.features import UrlVectorizer
from src.log import get_logger
from src.metrics import calibrate_threshold, recall_at_threshold

log = get_logger("models")


@dataclass
class TrainedModel:
    """A fitted model with its calibration, fixed threshold and training footprint."""

    model: object
    pipe: UrlVectorizer
    calibrator: IsotonicRegression
    prior_odds: float  # phishing : benign odds in the training data
    threshold: float  # raw score at the validation 1% FPR
    r_val: float  # validation recall at `threshold`
    train_url_keys: set = field(default_factory=set)
    train_benign_domain_keys: set = field(default_factory=set)
    mode_odds: dict = field(default_factory=dict)  # phishing : benign odds per stream mode


def _validation_mask(df: pd.DataFrame, frac: float, seed: int) -> np.ndarray:
    """Hold out `frac` of phishing campaigns and of benign domains (by group, never by row)."""
    rng = np.random.default_rng(seed)
    group = np.where(
        df["label"] == 1, "c" + df["campaign_key"].astype(str), "d" + df["domain_key"].astype(str)
    )
    uniq = np.unique(group)
    held = set(uniq[rng.random(len(uniq)) < frac])
    return np.isin(group, list(held))


def train(df: pd.DataFrame, kind: str, cfg: dict, seed: int) -> TrainedModel:
    """Fit `kind` ("logreg") on labeled rows: url, label, campaign_key, domain_key, url_key."""
    if kind != "logreg":
        raise NotImplementedError(f"model kind {kind!r}: HistGradientBoosting arrives in step 6")
    m = cfg["model"]
    val = _validation_mask(df, m["val_fraction"], seed)
    fit_df, val_df = df[~val], df[val]
    if fit_df["label"].nunique() < 2 or val_df["label"].nunique() < 2:
        raise ValueError("training and validation parts both need phishing and benign rows")
    pipe = UrlVectorizer(cfg["features"]).fit(fit_df["url"])
    lr = LogisticRegression(
        C=m["logreg"]["C"],
        max_iter=m["logreg"]["max_iter"],
        class_weight=m["logreg"]["class_weight"],
        random_state=seed,
    ).fit(pipe.transform(fit_df["url"]), fit_df["label"])
    s_val = lr.predict_proba(pipe.transform(val_df["url"]))[:, 1]
    calibrator = IsotonicRegression(out_of_bounds="clip").fit(s_val, val_df["label"])
    t = calibrate_threshold(s_val[val_df["label"].to_numpy() == 0], m["fpr"])
    r_val = recall_at_threshold(val_df["label"], s_val, t)
    n_pos = int((df["label"] == 1).sum())
    log.info(
        "trained %s on %d rows (%d phishing), validation %d rows; t=%.4f, r_val=%.3f",
        kind,
        len(fit_df),
        (fit_df["label"] == 1).sum(),
        len(val_df),
        t,
        r_val,
    )
    return TrainedModel(
        model=lr,
        pipe=pipe,
        calibrator=calibrator,
        prior_odds=n_pos / max(len(df) - n_pos, 1),
        threshold=t,
        r_val=r_val,
        train_url_keys=set(df["url_key"]),
        train_benign_domain_keys=set(df.loc[df["label"] == 0, "domain_key"]),
        mode_odds={k: 1 / v["benign_ratio"] for k, v in cfg["modes"].items()},
    )


def score(m: TrainedModel, df: pd.DataFrame) -> np.ndarray:
    """Raw phishing probability from the URL text."""
    return m.model.predict_proba(m.pipe.transform(df["url"]))[:, 1]


def calibrated(m: TrainedModel, df: pd.DataFrame, mode: str) -> np.ndarray:
    """Isotonic-calibrated probability, prior-corrected from training odds to the mode's odds."""
    p = np.clip(m.calibrator.predict(score(m, df)), 0.0, 1.0)
    r = m.mode_odds[mode] / m.prior_odds
    return p * r / (p * r + (1 - p))


def exclude_seen(df: pd.DataFrame, m: TrainedModel) -> pd.DataFrame:
    """Drop rows whose URL was in training, and benign rows from the model's training domains."""
    seen = df["url_key"].isin(m.train_url_keys)
    dom = (df["label"] == 0) & df["domain_key"].isin(m.train_benign_domain_keys)
    return df[~(seen | dom)]
