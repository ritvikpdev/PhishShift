"""Classifiers, calibration and the fixed threshold (design 4.1)."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from src.features import UrlVectorizer, engineered, fit_bins
from src.log import get_logger
from src.metrics import calibrate_threshold, recall_at_threshold

log = get_logger("models")
KINDS = ("logreg", "hgb")


class FeaturePipe:
    """URL rows -> model inputs, fitted on the training window only.

    logreg: scaled engineered features + token/char TF-IDF (CSR). hgb: engineered features + an
    SVD of the char TF-IDF (dense).
    """

    def __init__(self, kind: str, cfg: dict, seed: int) -> None:
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        self.kind, self.cfg, self.seed = kind, cfg, seed

    def _eng(self, df: pd.DataFrame) -> pd.DataFrame:
        f = self.cfg["features"]
        return engineered(df, self.bins, f["sensitive_keywords"], self.cfg["shared_hosts"])

    def fit(self, df: pd.DataFrame) -> FeaturePipe:
        """Fit bins, vectorizers and the scaler or SVD on training rows."""
        self.bins = fit_bins(df)
        self.vec = UrlVectorizer(self.cfg["features"]).fit(df["url"])
        eng = self._eng(df)
        if self.kind == "logreg":
            self.scaler = StandardScaler().fit(eng)
        else:
            char = self.vec.char.transform(df["url"])
            k = min(self.cfg["features"]["svd_components"], char.shape[1] - 1)
            self.svd = TruncatedSVD(n_components=k, random_state=self.seed).fit(char)
        return self

    def transform(self, df: pd.DataFrame) -> sparse.csr_matrix | np.ndarray:
        """Model inputs for any rows (text matrices stay sparse for logreg)."""
        eng = self._eng(df)
        if self.kind == "logreg":
            scaled = sparse.csr_matrix(self.scaler.transform(eng))
            return sparse.hstack([scaled, self.vec.transform(df["url"])], format="csr")
        return np.hstack([eng.to_numpy(), self.svd.transform(self.vec.char.transform(df["url"]))])


@dataclass
class TrainedModel:
    """A fitted model with its calibration, fixed threshold and training footprint."""

    model: object
    pipe: FeaturePipe
    calibrator: IsotonicRegression
    prior_odds: float  # phishing : benign odds in the training data
    threshold: float  # raw score at the validation 1% FPR
    r_val: float  # validation recall at `threshold`
    train_url_keys: set = field(default_factory=set)
    train_benign_domain_keys: set = field(default_factory=set)
    mode_odds: dict = field(default_factory=dict)  # phishing : benign odds per stream mode
    val: pd.DataFrame | None = None  # label, score, group of the validation rows (for CIs)


def _groups(df: pd.DataFrame) -> np.ndarray:
    """Resampling groups: campaign for phishing, domain for benign; a row without one (an analyst
    label flipped to the other class) is its own group."""

    def key(col: str, prefix: str) -> np.ndarray:
        v = df[col].astype("object")
        own = "u" + df["url_key"].astype(str)
        return np.where(v.notna(), prefix + v.astype(str), own).astype(str)

    return np.where(df["label"] == 1, key("campaign_key", "c"), key("domain_key", "d"))


def _validation_mask(df: pd.DataFrame, frac: float, seed: int) -> np.ndarray:
    """Hold out `frac` of phishing campaigns and of benign domains (by group, never by row)."""
    rng = np.random.default_rng(seed)
    group = _groups(df)
    uniq = np.unique(group)
    held = set(uniq[rng.random(len(uniq)) < frac])
    return np.isin(group, list(held))


def _estimator(kind: str, cfg: dict, seed: int) -> object:
    m = cfg["model"]
    if kind == "logreg":
        return LogisticRegression(
            C=m["logreg"]["C"],
            max_iter=m["logreg"]["max_iter"],
            class_weight=m["logreg"]["class_weight"],
            random_state=seed,
        )
    return HistGradientBoostingClassifier(
        max_iter=m["hgb"]["max_iter"], class_weight="balanced", random_state=seed
    )


def train(df: pd.DataFrame, kind: str, cfg: dict, seed: int) -> TrainedModel:
    """Fit `kind` (logreg | hgb) on labeled rows: url, label, campaign_key, domain_key, url_key.

    An optional `sample_weight` column weights the fitting rows (design 4.7: rows matching an
    active theme). Validation holds out campaigns and benign domains; isotonic calibration and the
    fixed threshold (score at `model.fpr` on validation benign) come from it.
    """
    m = cfg["model"]
    val = _validation_mask(df, m["val_fraction"], seed)
    fit_df, val_df = df[~val], df[val]
    if fit_df["label"].nunique() < 2 or val_df["label"].nunique() < 2:
        raise ValueError("training and validation parts both need phishing and benign rows")
    pipe = FeaturePipe(kind, cfg, seed).fit(fit_df)
    weight = fit_df["sample_weight"].to_numpy() if "sample_weight" in fit_df else None
    est = _estimator(kind, cfg, seed).fit(
        pipe.transform(fit_df), fit_df["label"], sample_weight=weight
    )
    s_val = est.predict_proba(pipe.transform(val_df))[:, 1]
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
        model=est,
        pipe=pipe,
        calibrator=calibrator,
        prior_odds=n_pos / max(len(df) - n_pos, 1),
        threshold=t,
        r_val=r_val,
        train_url_keys=set(df["url_key"]),
        train_benign_domain_keys=set(df.loc[df["label"] == 0, "domain_key"]),
        mode_odds={k: 1 / v["benign_ratio"] for k, v in cfg["modes"].items()},
        val=pd.DataFrame(
            {"label": val_df["label"].to_numpy(), "score": s_val, "group": _groups(val_df)}
        ),
    )


def score(m: TrainedModel, df: pd.DataFrame) -> np.ndarray:
    """Raw phishing probability from the URL text."""
    return m.model.predict_proba(m.pipe.transform(df))[:, 1]


def calibrate_scores(m: TrainedModel, s: np.ndarray, mode: str) -> np.ndarray:
    """Calibrated, prior-corrected probability from raw scores `s` (no re-scoring)."""
    p = np.clip(m.calibrator.predict(s), 0.0, 1.0)
    r = m.mode_odds[mode] / m.prior_odds
    return p * r / (p * r + (1 - p))


def calibrated(m: TrainedModel, df: pd.DataFrame, mode: str) -> np.ndarray:
    """Isotonic-calibrated probability, prior-corrected from training odds to the mode's odds."""
    return calibrate_scores(m, score(m, df), mode)


def exclude_seen(df: pd.DataFrame, m: TrainedModel) -> pd.DataFrame:
    """Drop rows whose URL was in training, and benign rows from the model's training domains."""
    seen = df["url_key"].isin(m.train_url_keys)
    dom = (df["label"] == 0) & df["domain_key"].isin(m.train_benign_domain_keys)
    return df[~(seen | dom)]
