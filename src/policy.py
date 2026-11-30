"""What to label and when to retrain (design 4.7)."""

import numpy as np
import pandas as pd


def select(candidates, strategy, budget, random_share, model, ref, themes, seed) -> pd.Index:
    """Index of `budget` candidates to label. Skeleton: the `random` strategy only."""
    if strategy != "random":
        raise NotImplementedError(f"strategy {strategy!r} arrives in step 13")
    rng = np.random.default_rng(seed)
    n = min(budget, len(candidates))
    return candidates.index[np.sort(rng.choice(len(candidates), size=n, replace=False))]


def simulate_labels(df: pd.DataFrame, flip_rate: float, seed: int) -> pd.DataFrame:
    """Analyst labels: `label_observed` is `label` flipped with probability `flip_rate`."""
    rng = np.random.default_rng(seed)
    flip = rng.random(len(df)) < flip_rate
    return df.assign(label_observed=np.where(flip, 1 - df["label"], df["label"]).astype("int8"))


def budget_experiment(alarm_week, cfg, seed) -> pd.DataFrame:
    """Strategies x budgets x analyst noise at one alarm. Built in step 13."""
    raise NotImplementedError("design step 13")


def recall_recovered(
    r_policy: float, r_none: float, r_oracle: float, min_gap: float
) -> float | None:
    """(R_policy - R_none) / (R_oracle - R_none); None when the oracle gap is below `min_gap`."""
    gap = r_oracle - r_none
    return None if gap < min_gap else float((r_policy - r_none) / gap)


def run_policy(name, mode, cfg) -> pd.DataFrame:
    """Static / weekly / every-4-weeks / alarm-triggered retraining. Built in step 13."""
    raise NotImplementedError("design step 13")
