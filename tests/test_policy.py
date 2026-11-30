import numpy as np
import pandas as pd
import pytest

from src import policy


def test_random_select_is_seeded_and_capped():
    cand = pd.DataFrame({"x": range(50)}, index=range(100, 150))
    a = policy.select(cand, "random", 10, 0.2, None, None, None, seed=1)
    assert len(a) == 10 and set(a) <= set(cand.index)
    assert a.equals(policy.select(cand, "random", 10, 0.2, None, None, None, seed=1))
    assert len(policy.select(cand, "random", 500, 0.2, None, None, None, seed=1)) == 50
    with pytest.raises(ValueError):
        policy.select(cand, "magic", 10, 0.2, None, None, None, seed=1)


def _cands(n=1000):
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "score": rng.random(n),
            "novelty": rng.random(n),
            "theme_match": rng.random(n) < 0.05,
        },
        index=np.arange(5000, 5000 + n),
    )


class _M:
    threshold = 0.5


@pytest.mark.parametrize("strategy", policy.STRATEGIES)
def test_every_strategy_returns_budget_unique_rows(strategy):
    pick = policy.select(_cands(), strategy, 100, 0.2, _M(), None, None, seed=3)
    assert len(pick) == 100 and pick.is_unique and pick.isin(_cands().index).all()


def test_targeted_strategies_rank_as_designed():
    c = _cands()
    unc = c.loc[policy.select(c, "uncertainty", 100, 0.0, _M(), None, None, 0)]
    assert (unc["score"] - 0.5).abs().max() < 0.06
    nov = c.loc[policy.select(c, "novelty", 100, 0.0, _M(), None, None, 0)]
    assert nov["novelty"].min() >= c["novelty"].quantile(0.89)
    pat = c.loc[policy.select(c, "pattern", 100, 0.0, _M(), None, None, 0)]
    assert pat["theme_match"].sum() == c["theme_match"].sum()  # every theme match is taken first
    mixed = c.loc[policy.select(c, "mixed", 100, 0.2, _M(), None, None, 0)]
    assert len(mixed) == 100


def test_simulated_analyst_flip_rate():
    df = pd.DataFrame({"label": np.r_[np.zeros(5000), np.ones(5000)].astype(int)})
    out = policy.simulate_labels(df, 0.1, seed=0)
    assert abs((out["label_observed"] != out["label"]).mean() - 0.1) < 0.02
    assert (policy.simulate_labels(df, 0.0, 0)["label_observed"] == df["label"]).all()


def test_recall_recovered_guard():
    assert policy.recall_recovered(0.7, 0.5, 0.9, 0.02) == pytest.approx(0.5)
    assert policy.recall_recovered(0.7, 0.5, 0.51, 0.02) is None
