"""Label-free signals against a reference (design 4.3). Inputs pass through `drop_labels`.

Two layers, so experiments reuse work (CLAUDE.md performance rules):
- `row_cache(ref, df)`: per-row inputs, computed once per row (score, calibrated p, novelty, rule
  orphan flag, top engineered features, hashed n-gram counts, hashed TF-IDF).
- `week_signals(...)`: cheap aggregation of cached rows into one week's signals for a (slice,
  reference) pair. `signals(...)` is the one-call form of both.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.spatial.distance import jensenshannon
from sklearn.cluster import MiniBatchKMeans
from sklearn.preprocessing import normalize

from src import features, patterns
from src.estimate import model_aware_drift
from src.features import ENGINEERED, HashedNgrams
from src.models import TrainedModel, calibrate_scores, score
from src.streams import drop_labels

SLICES = ("risky", "novel", "whole")
REFERENCES = ("anchor", "recent")
SIGNALS = ("s1", "s2", "s3", "s4", "d1", "e1", "b1", "b2", "b3")
_KMEANS_BATCH = 4096


def fit_rules(train: pd.DataFrame, cfg: dict) -> dict:
    """Strong rules on labeled training rows, with the bins and vocabulary they were mined with."""
    p, f = cfg["patterns"], cfg["features"]
    bins = features.fit_bins(train)
    vocab = features.token_vocab(train["url"], p["token_min_count"])
    tx = features.transactions(train, bins, vocab, f["sensitive_keywords"], cfg["shared_hosts"])
    rules = patterns.focused_rules(
        tx, train["label"].to_numpy(), p["min_class_support"], p["max_len"]
    )
    strong = patterns.strong_rules(rules, p["strong_conf"], p["strong_g2"])
    return {"antecedents": list(strong["antecedent"]), "bins": bins, "vocab": vocab}


def _week_col(df: pd.DataFrame) -> str:
    return "synthetic_week" if "synthetic_week" in df.columns else "week_key"


@dataclass
class Reference:
    """Everything signals compare against, fitted on the anchor only (unlabeled monitored stream of
    the training weeks). Reference weeks are never used here; they only feed the null."""

    cfg: dict
    model: TrainedModel
    mode: str
    rules: dict | None
    ngrams: HashedNgrams
    tfidf: HashedNgrams
    centroids: np.ndarray
    cutoffs: dict
    d1_weights: pd.Series
    b3_features: list
    psi_bins: dict
    anchor_rows: pd.DataFrame = field(repr=False)
    anchor_ngrams: sparse.csr_matrix = field(repr=False)

    @classmethod
    def fit(
        cls,
        anchor: pd.DataFrame,
        model: TrainedModel,
        strong_rules: dict | None,
        cfg: dict,
        mode: str = "realistic",
    ) -> Reference:
        """Fit on `anchor`, which must not carry a label column."""
        if "label" in anchor.columns:
            raise ValueError("anchor must be unlabeled: pass it through streams.drop_labels")
        anchor = drop_labels(anchor)
        sig, f = cfg["signals"], cfg["features"]
        n = sig["ngram_n"]
        tfidf = HashedNgrams(f["hash_features"], tuple(f["char_ngrams"]), use_idf=True).fit(
            anchor["url"]
        )
        x = normalize(tfidf.transform(anchor["url"]))
        k = min(sig["ref_centroids_k"], x.shape[0] - 1)
        km = MiniBatchKMeans(
            n_clusters=k, random_state=cfg["seed"], n_init=3, batch_size=_KMEANS_BATCH
        )
        centroids = normalize(km.fit(x).cluster_centers_)
        coef = getattr(model.model, "coef_", None)
        if coef is not None:
            w = pd.Series(np.abs(coef.ravel()[: len(ENGINEERED)]), index=ENGINEERED)
        else:  # tree models: no coefficients; weight engineered features equally
            w = pd.Series(1.0, index=ENGINEERED)
        d1 = w.sort_values(ascending=False).head(sig["d1_top_features"])
        b3 = list(w.sort_values(ascending=False).head(sig["psi_top_features"]).index)
        ref = cls(
            cfg=cfg,
            model=model,
            mode=mode,
            rules=strong_rules,
            ngrams=HashedNgrams(f["hash_features"], (n, n), use_idf=False),
            tfidf=tfidf,
            centroids=centroids,
            cutoffs={},
            d1_weights=d1,
            b3_features=b3,
            psi_bins={},
            anchor_rows=pd.DataFrame(),
            anchor_ngrams=sparse.csr_matrix((0, 0)),
        )
        rows, grams = row_cache(ref, anchor)
        ref.cutoffs = {
            "risky": float(np.quantile(rows["score"], 1 - sig["risky_top_q"])),
            "novel": float(np.quantile(rows["novelty"], 1 - sig["novel_top_q"])),
        }
        feats = sorted(set(d1.index) | set(b3))
        ref.psi_bins = {
            c: np.unique(np.quantile(rows[c], np.linspace(0, 1, sig["psi_bins"] + 1)))
            for c in feats
        }
        ref.anchor_rows, ref.anchor_ngrams = rows, grams
        return ref


def row_cache(ref: Reference, df: pd.DataFrame) -> tuple[pd.DataFrame, sparse.csr_matrix]:
    """Per-row signal inputs (label-free) and the rows' hashed n-gram counts (CSR, aligned).

    Columns: url_key, week column, score, p (calibrated, prior-corrected), novelty, orphan (no
    strong-rule antecedent matches), and the engineered features used by D1 and B3.
    """
    df = drop_labels(df).reset_index(drop=True)
    s = score(ref.model, df)
    x = normalize(ref.tfidf.transform(df["url"]))
    novelty = 1 - np.asarray((x @ ref.centroids.T).max(axis=1)).ravel()
    out = df[[c for c in ("url_key", _week_col(df)) if c in df.columns]].copy()
    out["score"] = s
    out["p"] = calibrate_scores(ref.model, s, ref.mode)
    out["novelty"] = novelty
    if ref.rules and ref.rules["antecedents"]:
        f = ref.cfg["features"]
        r = ref.rules
        tx = features.transactions(
            df, r["bins"], r["vocab"], f["sensitive_keywords"], ref.cfg["shared_hosts"]
        )
        out["orphan"] = ~patterns.matches_any(tx, r["antecedents"])
    else:
        out["orphan"] = np.nan
    eng = features.engineered(
        df, ref.model.pipe.bins, ref.cfg["features"]["sensitive_keywords"], ref.cfg["shared_hosts"]
    )
    for c in sorted(set(ref.d1_weights.index) | set(ref.b3_features)):
        out[c] = eng[c].to_numpy()
    return out, ref.ngrams.transform(df["url"]).tocsr()


def _dist(grams: sparse.csr_matrix, mask: np.ndarray) -> np.ndarray:
    counts = np.asarray(grams[mask].sum(axis=0)).ravel()
    return counts / counts.sum() if counts.sum() > 0 else counts


def _mask(ref: Reference, rows: pd.DataFrame, slice_name: str) -> np.ndarray:
    if slice_name == "risky":
        return (rows["score"] > ref.cutoffs["risky"]).to_numpy()
    if slice_name == "novel":
        return (rows["novelty"] > ref.cutoffs["novel"]).to_numpy()
    return np.ones(len(rows), dtype=bool)


def recent_centroids(ref: Reference, x: sparse.csr_matrix) -> sparse.csr_matrix:
    """Centroids of the recent rows `x` (L2-normalised hashed TF-IDF): each row joins its nearest
    anchor centroid and each group's mean is renormalised (one k-means update; sparse, no refit)."""
    nearest = np.asarray((x @ ref.centroids.T).argmax(axis=1)).ravel()
    groups = sparse.csr_matrix(
        (np.ones(len(nearest)), (nearest, np.arange(len(nearest)))),
        shape=(ref.centroids.shape[0], len(nearest)),
    )
    means = groups @ x
    keep = np.asarray(means.getnnz(axis=1) > 0).ravel()
    return normalize(means[keep])


def _recent_novelty(ref: Reference, x_recent: sparse.csr_matrix, x_now: sparse.csr_matrix) -> float:
    """Mean 1 - max cosine of the current rows to the recent rows' centroids."""
    if x_recent.shape[0] == 0 or x_now.shape[0] == 0:
        return float("nan")
    c = recent_centroids(ref, x_recent)
    return float(np.mean(1 - (x_now @ c.T).max(axis=1).toarray().ravel()))


def encode(ref: Reference, urls: pd.Series) -> sparse.csr_matrix:
    """L2-normalised hashed TF-IDF rows (anchor IDF), as used for novelty."""
    return normalize(ref.tfidf.transform(urls)).tocsr()


def week_signals(
    ref: Reference,
    rows: pd.DataFrame,
    grams: sparse.csr_matrix,
    slice_name: str,
    reference: str,
    recent: tuple[pd.DataFrame, sparse.csr_matrix, sparse.csr_matrix, sparse.csr_matrix]
    | None = None,
) -> dict[str, float]:
    """Signals of one week's cached rows for (slice, reference).

    For reference "recent", `recent` = (rows, grams, `encode`d recent rows, `encode`d rows of this
    week) for weeks w-5..w-1. Baselines B1-B3 and E1 are whole-stream, anchor-only values; S4
    does not depend on the reference; the whole stream has no S4.
    """
    if slice_name not in SLICES or reference not in REFERENCES:
        raise ValueError(f"unknown slice/reference {slice_name!r}/{reference!r}")
    sig = ref.cfg["signals"]
    m = _mask(ref, rows, slice_name)
    now = rows[m]
    out = dict.fromkeys(SIGNALS, float("nan"))
    if reference == "anchor":
        base_rows, base_grams = ref.anchor_rows, ref.anchor_ngrams
    else:
        if recent is None:
            raise ValueError("reference 'recent' needs the recent weeks' cached rows")
        base_rows, base_grams = recent[0], recent[1]
    bm = _mask(ref, base_rows, slice_name)
    if m.any() and bm.any():
        out["s1"] = float(jensenshannon(_dist(base_grams, bm), _dist(grams, m), base=2) ** 2)
        out["d1"] = model_aware_drift(
            base_rows[bm], now, ref.d1_weights, {c: ref.psi_bins[c] for c in ref.d1_weights.index}
        )
    if m.any():
        out["s2"] = (
            float(np.nanmean(now["orphan"].astype(float)))
            if now["orphan"].notna().any()
            else np.nan
        )
        if reference == "anchor":
            out["s3"] = float(now["novelty"].mean())
        else:
            out["s3"] = _recent_novelty(ref, recent[2][bm], recent[3][m])
    if slice_name != "whole":
        out["s4"] = float(m.mean())
    out["e1"] = _e1(rows, ref.model.threshold)
    if reference == "anchor" and slice_name == "whole":
        lo, hi = sig["uncertainty_band"]
        s = rows["score"]
        out["b1"] = float(((s >= lo) & (s <= hi)).mean())
        out["b2"] = float(abs(s.mean() - ref.anchor_rows["score"].mean()))
        out["b3"] = float(
            np.mean(
                [
                    model_aware_drift(
                        ref.anchor_rows, rows, pd.Series({c: 1.0}), {c: ref.psi_bins[c]}
                    )
                    for c in ref.b3_features
                ]
            )
        )
    return out


def _e1(rows: pd.DataFrame, t: float) -> float:
    """E1: sum of p for rows scored above the fixed threshold over the sum of all p."""
    p, s = rows["p"].to_numpy(), rows["score"].to_numpy()
    total = p.sum()
    return float(p[s > t].sum() / total) if total > 0 else float("nan")


def novelty(ref: Reference, df: pd.DataFrame) -> np.ndarray:
    """1 - max cosine similarity of each URL to the anchor centroids (hashed TF-IDF)."""
    x = normalize(ref.tfidf.transform(drop_labels(df)["url"]))
    return 1 - np.asarray((x @ ref.centroids.T).max(axis=1)).ravel()


def signals(
    ref: Reference, stream: pd.DataFrame, slice_name: str, reference: str
) -> dict[str, float]:
    """Signals of the latest week in `stream`.

    For reference "recent", `stream` must also hold the preceding `detect.recent_weeks` weeks; for
    "anchor", every row is treated as the week. The stream is cut to `UNLABELED_COLUMNS` first.
    """
    stream = drop_labels(stream)
    if reference == "anchor":
        rows, grams = row_cache(ref, stream)
        return week_signals(ref, rows, grams, slice_name, reference)
    col = _week_col(stream)
    weeks = sorted(stream[col].unique())
    cur = stream[stream[col] == weeks[-1]]
    prev = stream[stream[col].isin(weeks[-1 - ref.cfg["detect"]["recent_weeks"] : -1])]
    rows, grams = row_cache(ref, cur)
    prow, pgrams = row_cache(ref, prev)
    recent = (prow, pgrams, encode(ref, prev["url"]), encode(ref, cur["url"]))
    return week_signals(ref, rows, grams, slice_name, "recent", recent)


def run_signals(
    ref: Reference,
    rows: pd.DataFrame,
    grams: sparse.csr_matrix,
    urls: pd.Series,
    weeks: list[int],
    slices: tuple = SLICES,
    references: tuple = REFERENCES,
    x: sparse.csr_matrix | None = None,
) -> pd.DataFrame:
    """Signal table for `weeks` from one run's cached rows (anchor weeks included in `rows`, so
    the first weeks' recent reference can reach back into them).

    `rows`, `grams` and `urls` are aligned; `rows` carries the week column. One row per (week,
    slice, reference) with the columns of `SIGNALS`.
    """
    col = _week_col(rows)
    wk = rows[col].to_numpy()
    n_recent = ref.cfg["detect"]["recent_weeks"]
    x_all = encode(ref, urls) if x is None else x
    all_weeks = sorted(np.unique(wk))
    out = []
    for w in weeks:  # loop over weeks
        now = wk == w
        r_now, g_now, x_now = rows[now].reset_index(drop=True), grams[now], x_all[now]
        prev_weeks = [x for x in all_weeks if x < w][-n_recent:]
        prev = np.isin(wk, prev_weeks)
        recent = (rows[prev].reset_index(drop=True), grams[prev], x_all[prev], x_now)
        for s in slices:
            for r in references:
                vals = week_signals(ref, r_now, g_now, s, r, recent if r == "recent" else None)
                out.append({col: int(w), "slice": s, "reference": r, **vals})
    return pd.DataFrame(out)


@dataclass
class UrlCache:
    """Per-URL signal inputs for one reference, looked up by url_key, so every run that draws the
    same URL reuses its row (score, novelty, rule flags, features, n-grams, TF-IDF)."""

    rows: pd.DataFrame
    grams: sparse.csr_matrix
    x: sparse.csr_matrix
    pos: pd.Series

    @classmethod
    def build(cls, ref: Reference, urls: pd.DataFrame) -> UrlCache:
        """Cache the distinct (url_key, url) rows of `urls`."""
        uniq = urls[["url_key", "url"]].drop_duplicates("url_key").reset_index(drop=True)
        rows, grams = row_cache(ref, uniq)
        return cls(
            rows=rows.drop(columns=[c for c in ("week_key", "synthetic_week") if c in rows]),
            grams=grams,
            x=encode(ref, uniq["url"]),
            pos=pd.Series(np.arange(len(uniq)), index=uniq["url_key"].to_numpy()),
        )

    def take(
        self, stream: pd.DataFrame
    ) -> tuple[pd.DataFrame, sparse.csr_matrix, sparse.csr_matrix]:
        """(rows with the stream's week column, n-grams, TF-IDF) for every row of `stream`."""
        idx = self.pos.loc[stream["url_key"].to_numpy()].to_numpy()
        col = _week_col(stream)
        rows = self.rows.iloc[idx].reset_index(drop=True).assign(**{col: stream[col].to_numpy()})
        return rows, self.grams[idx], self.x[idx]
