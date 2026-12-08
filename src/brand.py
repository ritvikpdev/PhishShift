"""Brand-similarity features and the base-model test summary (feedback add-on, kept apart from the
final run: settings in config_feedback.yaml, outputs in reports/feedback/).

Features use only the URL text and its registered domain. A fixed list of top domains (Tranco top
N, read once) supplies brand names; no URL's own rank is used, and an exact match to a brand is
never a feature, because the benign panel is drawn from Tranco and that would leak the label.
"""

import duckdb
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from src.features import split_url
from src.log import get_logger
from src.metrics import calibrate_threshold, recall_at_fpr, recall_at_threshold
from src.models import (
    FeaturePipe,
    TrainedModel,
    _estimator,
    _groups,
    _validation_mask,
    exclude_seen,
    score,
)

log = get_logger("brand")
BRAND_FEATURES = ["brand_outside", "brand_combo", "brand_lookalike"]


def brand_list(top_domains: pd.Series, top_n: int, min_len: int) -> list[str]:
    """Brand names: first label of each of the first `top_n` domains, at least `min_len` long."""
    labels = top_domains.head(top_n).str.lower().str.split(".").str[0]
    return sorted(set(labels[labels.str.len() >= min_len]))


def normalize_label(labels: pd.Series, homoglyphs: dict[str, str]) -> pd.Series:
    """Undo common look-alike swaps (e.g. 0 -> o, 1 -> l, rn -> m) before comparing to brands."""
    out = labels.str.lower()
    for a, b in sorted(homoglyphs.items(), key=lambda kv: -len(kv[0])):  # multi-char swaps first
        out = out.str.replace(a, b, regex=False)
    return out


def lookalike(
    labels: pd.Series, brands: list[str], homoglyphs: dict, edit_ratio: float
) -> np.ndarray:
    """1 if a registered label imitates a brand without being it: equal after undoing look-alike
    swaps, or within max(1, floor(len(brand) * edit_ratio)) edits. Exact brand labels give 0."""
    raw = labels.str.lower().reset_index(drop=True)
    uniq = pd.DataFrame({"raw": raw.unique()})
    uniq["norm"] = normalize_label(uniq["raw"], homoglyphs)
    b = pd.DataFrame({"brand": brands})
    b["max_edit"] = np.maximum(1, np.floor(b["brand"].str.len() * edit_ratio)).astype(int)
    con = duckdb.connect()
    con.register("u", uniq)
    con.register("b", b)
    hit = con.execute(
        """
        select u.raw, max(case when u.raw <> b.brand and (u.norm = b.brand
                 or levenshtein(u.norm, b.brand) <= b.max_edit) then 1 else 0 end) as hit,
               max(case when u.raw = b.brand then 1 else 0 end) as exact
        from u cross join b group by u.raw
        """
    ).df()
    con.close()
    flag = hit.set_index("raw")
    flag = flag["hit"].where(flag["exact"] == 0, 0)  # a brand's own domain is not a look-alike
    return raw.map(flag).fillna(0).to_numpy(dtype=float)


def brand_features(
    df: pd.DataFrame, brands: list[str], homoglyphs: dict, edit_ratio: float
) -> pd.DataFrame:
    """Three 0/1 features per row from `url` and `registered_domain`:

    brand_outside: a brand name appears in the subdomain, path or query, and the registered
    domain is not that brand (apple.com.login-verify.example). brand_combo: the registered label
    contains a brand but is not it (paypal-secure.com). brand_lookalike: see `lookalike`.
    """
    url = df["url"].str.lower().reset_index(drop=True)
    rd = df["registered_domain"].str.lower().reset_index(drop=True)
    label = rd.str.split(".").str[0]
    parts = split_url(url).assign(rd=rd)
    con = duckdb.connect()
    con.register("p", parts[["host", "path", "query", "rd"]])
    outside = con.execute(  # the URL text minus its registered domain
        """select case when ends_with(host, rd) then left(host, length(host) - length(rd))
                       else host end || '/' || path || '?' || query as t from p"""
    ).df()["t"]
    con.close()
    pattern = "(" + "|".join(sorted(brands, key=len, reverse=True)) + ")"
    found = outside.str.findall(pattern).explode().dropna()
    brand_outside = (found != label.reindex(found.index)).groupby(level=0).any()
    in_label = label.str.findall(pattern).explode().dropna()
    combo = (in_label != label.reindex(in_label.index)).groupby(level=0).any()
    out = pd.DataFrame(
        {
            "brand_outside": brand_outside.reindex(range(len(url)), fill_value=False).to_numpy(),
            "brand_combo": combo.reindex(range(len(url)), fill_value=False).to_numpy(),
            "brand_lookalike": lookalike(label, brands, homoglyphs, edit_ratio),
        }
    ).astype(float)
    out.index = df.index
    return out


class BrandPipe(FeaturePipe):
    """The step 6 feature pipeline plus the three brand features (rows need `registered_domain`)."""

    def __init__(self, kind: str, cfg: dict, seed: int, brands: list[str], fb: dict) -> None:
        super().__init__(kind, cfg, seed)
        self.brands, self.fb = brands, fb

    def _eng(self, df: pd.DataFrame) -> pd.DataFrame:
        extra = brand_features(df, self.brands, self.fb["homoglyphs"], self.fb["edit_ratio"])
        return pd.concat([super()._eng(df), extra], axis=1)


def train_with_pipe(
    df: pd.DataFrame, kind: str, cfg: dict, seed: int, pipe: FeaturePipe
) -> TrainedModel:
    """`models.train` with a given (unfitted) feature pipeline: same split, calibration, threshold.

    With `FeaturePipe(kind, cfg, seed)` it reproduces `models.train` exactly (tested).
    """
    m = cfg["model"]
    val = _validation_mask(df, m["val_fraction"], seed)
    fit_df, val_df = df[~val], df[val]
    pipe = pipe.fit(fit_df)
    est = _estimator(kind, cfg, seed).fit(pipe.transform(fit_df), fit_df["label"])
    s_val = est.predict_proba(pipe.transform(val_df))[:, 1]
    t = calibrate_threshold(s_val[val_df["label"].to_numpy() == 0], m["fpr"])
    n_pos = int((df["label"] == 1).sum())
    model = TrainedModel(
        model=est,
        pipe=pipe,
        calibrator=IsotonicRegression(out_of_bounds="clip").fit(s_val, val_df["label"]),
        prior_odds=n_pos / max(len(df) - n_pos, 1),
        threshold=t,
        r_val=recall_at_threshold(val_df["label"], s_val, t),
        train_url_keys=set(df["url_key"]),
        train_benign_domain_keys=set(df.loc[df["label"] == 0, "domain_key"]),
        mode_odds={k: 1 / v["benign_ratio"] for k, v in cfg["modes"].items()},
        val=pd.DataFrame(
            {"label": val_df["label"].to_numpy(), "score": s_val, "group": _groups(val_df)}
        ),
    )
    log.info("trained %s (%s): t=%.4f, r_val=%.3f", kind, type(pipe).__name__, t, model.r_val)
    return model


def summary(y: np.ndarray, s: np.ndarray, t: float, fpr: float) -> dict[str, float]:
    """Pooled metrics at the fixed threshold `t`, plus threshold-free ROC-AUC and PR-AUC."""
    y = np.asarray(y)
    flag = np.asarray(s) > t
    tp, fp = int((flag & (y == 1)).sum()), int((flag & (y == 0)).sum())
    n_p, n_b = int((y == 1).sum()), int((y == 0).sum())
    return {
        "n_phish": n_p,
        "n_benign": n_b,
        "recall": tp / max(n_p, 1),
        "fpr": fp / max(n_b, 1),
        "precision": tp / max(tp + fp, 1),
        "roc_auc": float(roc_auc_score(y, s)),
        "pr_auc": float(average_precision_score(y, s)),
        "recall_at_1fpr": recall_at_fpr(y, s, fpr),
    }


def scored_test(model: TrainedModel, stream: pd.DataFrame) -> pd.DataFrame:
    """week_key, label and raw score of the test rows (rows seen in training dropped)."""
    ev = exclude_seen(stream, model)
    return pd.DataFrame(
        {
            "week_key": ev["week_key"].to_numpy(),
            "label": ev["label"].to_numpy(),
            "score": score(model, ev),
        }
    )


def paired_diff(
    a: pd.DataFrame, ta: float, b: pd.DataFrame, tb: float, n_boot: int, seed: int
) -> dict[str, float]:
    """B minus A in pooled recall and precision on the same test rows, with a 95% CI from
    resampling weeks (both models see the same resampled weeks)."""
    if not a[["week_key", "label"]].equals(b[["week_key", "label"]]):
        raise ValueError("paired_diff needs the same test rows in the same order")

    def counts(d: pd.DataFrame, t: float) -> pd.DataFrame:
        flag = d["score"] > t
        return (
            pd.DataFrame(
                {
                    "tp": flag & (d["label"] == 1),
                    "fp": flag & (d["label"] == 0),
                    "p": d["label"] == 1,
                    "week_key": d["week_key"],
                }
            )
            .groupby("week_key")
            .sum()
        )

    ca, cb = counts(a, ta), counts(b, tb)
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(ca), np.full(len(ca), 1 / len(ca)), size=n_boot)  # draws x weeks

    def pooled(c: pd.DataFrame, weights: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        tp, fp, p = (weights @ c[k].to_numpy(dtype=float) for k in ("tp", "fp", "p"))
        return tp / np.maximum(p, 1), tp / np.maximum(tp + fp, 1)

    one = np.ones((1, len(ca)))
    (ra, pa), (rb, pb) = pooled(ca, one), pooled(cb, one)
    (ra_s, pa_s), (rb_s, pb_s) = pooled(ca, w), pooled(cb, w)
    dr, dp = rb_s - ra_s, pb_s - pa_s
    return {
        "recall_diff": float(rb[0] - ra[0]),
        "recall_ci_lo": float(np.percentile(dr, 2.5)),
        "recall_ci_hi": float(np.percentile(dr, 97.5)),
        "precision_diff": float(pb[0] - pa[0]),
        "precision_ci_lo": float(np.percentile(dp, 2.5)),
        "precision_ci_hi": float(np.percentile(dp, 97.5)),
        "weeks": int(len(ca)),
    }


def prevalence(feats: pd.DataFrame, label: pd.Series) -> pd.DataFrame:
    """Share of phishing and of benign rows with each brand feature set."""
    return feats.groupby(label.to_numpy()).mean().T.rename(columns={0: "benign", 1: "phishing"})
