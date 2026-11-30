"""Shortcut audit: can URL form alone tell the classes apart? (design step 5)."""

import pandas as pd


def form_features(df) -> pd.DataFrame:
    """https, root_path, trailing_slash, has_query. Built in step 5."""
    raise NotImplementedError("design step 5")


def shortcut_audit(train, test, cfg) -> float:
    """ROC-AUC of a classifier on form features only. Built in step 5."""
    raise NotImplementedError("design step 5")
