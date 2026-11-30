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
    with pytest.raises(NotImplementedError):
        policy.select(cand, "uncertainty", 10, 0.2, None, None, None, seed=1)


def test_simulated_analyst_flip_rate():
    df = pd.DataFrame({"label": np.r_[np.zeros(5000), np.ones(5000)].astype(int)})
    out = policy.simulate_labels(df, 0.1, seed=0)
    assert abs((out["label_observed"] != out["label"]).mean() - 0.1) < 0.02
    assert (policy.simulate_labels(df, 0.0, 0)["label_observed"] == df["label"]).all()


def test_recall_recovered_guard():
    assert policy.recall_recovered(0.7, 0.5, 0.9, 0.02) == pytest.approx(0.5)
    assert policy.recall_recovered(0.7, 0.5, 0.51, 0.02) is None
