import numpy as np
import pytest

from src import explain, patterns


def test_g2_hand_computed_2x2():
    # 30 of 100 now vs 10 of 100 in the reference
    g2, p = patterns.g2_test(np.array([30]), 100, np.array([10]), 100)
    obs = np.array([30, 70, 10, 90])
    exp = np.array([20, 80, 20, 80])
    assert g2[0] == pytest.approx(2 * np.sum(obs * np.log(obs / exp)))
    assert p[0] < 0.001


def test_emerging_patterns_growth_and_counts():
    ref = [frozenset({"TLD=com"})] * 95 + [frozenset({"TLD=xyz", "KW=login"})] * 5
    now = [frozenset({"TLD=com"})] * 50 + [frozenset({"TLD=xyz", "KW=login"})] * 50
    ep = patterns.emerging_patterns(ref, now, min_support=0.1, min_count=5, min_growth=5, max_len=2)
    sets = set(ep["itemsets"])
    assert frozenset({"TLD=xyz", "KW=login"}) in sets and frozenset({"TLD=com"}) not in sets
    row = ep[ep["itemsets"] == frozenset({"TLD=xyz"})].iloc[0]
    assert (row["count_now"], row["count_ref"], row["growth"]) == (50, 5, pytest.approx(10.0))


def test_new_item_growth_uses_one_over_n_ref():
    ref = [frozenset({"A"})] * 10
    now = [frozenset({"B"})] * 10
    ep = patterns.emerging_patterns(ref, now, 0.5, 1, 5, 1)
    assert ep.loc[0, "growth"] == pytest.approx(1.0 / (1 / 10))


def test_bh_on_null_p_values_rejects_nothing():
    rng = np.random.default_rng(0)
    import pandas as pd

    ep = pd.DataFrame({"p_value": rng.uniform(0.05, 1, 200)})
    assert explain.significant_patterns(ep, 0.05).empty
    ep2 = pd.DataFrame({"p_value": [1e-6, 0.004, 0.5, 0.9]})
    assert len(explain.significant_patterns(ep2, 0.05)) == 2
