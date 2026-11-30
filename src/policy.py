"""What to label and when to retrain (design 4.7)."""

import numpy as np
import pandas as pd

STRATEGIES = ("random", "uncertainty", "novelty", "pattern", "mixed")


def _ranked(candidates: pd.DataFrame, strategy: str, threshold: float) -> np.ndarray:
    """Candidate positions, best first, for a targeted strategy."""
    if strategy == "uncertainty":  # closest to the decision threshold
        return np.argsort(np.abs(candidates["score"].to_numpy() - threshold), kind="stable")
    if strategy == "novelty":
        return np.argsort(-candidates["novelty"].to_numpy(), kind="stable")
    if strategy == "pattern":  # rows matching an active theme first, then by novelty
        key = np.lexsort(
            (-candidates["novelty"].to_numpy(), ~candidates["theme_match"].to_numpy(bool))
        )
        return key
    raise ValueError(f"unknown strategy {strategy!r}")


def select(candidates, strategy, budget, random_share, model, ref, themes, seed) -> pd.Index:
    """Index of `budget` candidates to label (design 4.7).

    `candidates` carries per-row `score`, `novelty` and `theme_match` (from the cached rows and the
    active themes). Targeted strategies spend `random_share` of the budget uniformly at random and
    the rest on their ranking: uncertainty = closest to `model.threshold`, novelty = highest
    novelty, pattern = theme matches first, mixed = half novelty and half uncertainty.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    rng = np.random.default_rng(seed)
    n = min(budget, len(candidates))
    if strategy == "random":
        return candidates.index[np.sort(rng.choice(len(candidates), size=n, replace=False))]
    n_rand = int(round(random_share * n))
    targeted = n - n_rand
    t = model.threshold
    if strategy == "mixed":
        order = [_ranked(candidates, "novelty", t), _ranked(candidates, "uncertainty", t)]
        quotas = [targeted // 2, targeted - targeted // 2]
    else:
        order, quotas = [_ranked(candidates, strategy, t)], [targeted]
    taken = np.zeros(len(candidates), dtype=bool)
    for ranking, q in zip(order, quotas, strict=True):  # loop over sub-strategies
        free = ranking[~taken[ranking]][:q]
        taken[free] = True
    rest = np.flatnonzero(~taken)
    taken[rng.choice(rest, size=min(n_rand, len(rest)), replace=False)] = True
    return candidates.index[np.flatnonzero(taken)]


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
