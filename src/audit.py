"""Shortcut audit: can URL form alone tell the classes apart? (design step 5).

A classifier on a few form features (scheme, root path, trailing slash, query) that are not about
phishing content. A high ROC-AUC means the classes differ in how they were collected, not in what
they are, and the main models could learn that shortcut.
"""

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from src.features import split_url
from src.static_sets import registered_domains


def form_features(df: pd.DataFrame) -> pd.DataFrame:
    """https, root_path, trailing_slash, has_query, has_subdomain (0/1) from the URL text."""
    p = split_url(df["url"])
    return pd.DataFrame(
        {
            "https": p["scheme"].str.lower().eq("https"),
            "root_path": p["path"].isin(["", "/"]) & p["query"].eq(""),
            "trailing_slash": p["path"].str.endswith("/"),
            "has_query": p["query"].ne(""),
            "has_subdomain": p["host"].str.lower().ne(registered_domains(df["url"])),
        },
        index=df.index,
    ).astype(float)


def shortcut_audit(train: pd.DataFrame, test: pd.DataFrame, cfg: dict) -> float:
    """ROC-AUC on `test` of a logistic regression fitted on `train`'s form features."""
    cols = cfg["audit"]["features"]
    x_tr, x_te = form_features(train)[cols], form_features(test)[cols]
    model = LogisticRegression(max_iter=cfg["model"]["logreg"]["max_iter"], class_weight="balanced")
    model.fit(x_tr, train["label"])
    return float(roc_auc_score(test["label"], model.predict_proba(x_te)[:, 1]))


def form_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Share of each form feature per class (label 1 = phishing, 0 = benign)."""
    return form_features(df).groupby(df["label"].to_numpy()).mean().rename_axis("label")
