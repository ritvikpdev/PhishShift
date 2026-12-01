import numpy as np
import pandas as pd
import pytest

from src import evaluate


def _results(lf_delay, base_delay, n_fam=6):
    rows = []
    for f in range(n_fam):
        for t in ("step", "ramp"):
            for r in (0.1, 0.4):
                rows.append(
                    {
                        "family_id": f,
                        "injection_type": t,
                        "rate": r,
                        "seed": 0,
                        "detector": "LF",
                        "censored_delay": lf_delay + f % 2,
                    }
                )
                rows.append(
                    {
                        "family_id": f,
                        "injection_type": t,
                        "rate": r,
                        "seed": 0,
                        "detector": "baseline:b1",
                        "censored_delay": base_delay + f % 2,
                    }
                )
    return pd.DataFrame(rows)


def test_paired_diff_positive_when_lf_faster():
    out = evaluate.paired_delay_diff(_results(1, 3), "LF", "baseline:b1", "family_id", 500, seed=0)
    assert (
        out["mean"] == pytest.approx(2.0)
        and out["ci_lo"] > 0
        and out["n_pairs"] == 24
        and out["p"] < 0.01
    )


def test_paired_diff_null_when_equal():
    out = evaluate.paired_delay_diff(_results(2, 2), "LF", "baseline:b1", "family_id", 500, seed=0)
    assert out["mean"] == 0 and out["ci_lo"] <= 0 <= out["ci_hi"]


def test_censored_delay_and_holm():
    res = pd.DataFrame(
        {
            "injection_type": ["step", "ramp"],
            "detected": [True, False],
            "delay_weeks": [1.0, np.nan],
        }
    )
    h = {"step": {"horizon": 4}, "ramp": {"horizon": 8}}
    assert evaluate.censored_delay(res, h).tolist() == [1.0, 9.0]
    p = pd.Series({"a": 0.01, "b": 0.04, "c": 0.03})
    adj = evaluate.holm(p)
    assert (
        adj["a"] == pytest.approx(0.03)
        and adj["c"] == pytest.approx(0.06)
        and adj["b"] == pytest.approx(0.06)
    )


def test_paired_diff_generic_value_and_empty():
    res = pd.DataFrame(
        {
            "strategy": ["random", "novelty"] * 6,
            "family_id": np.repeat([1, 2, 3], 4),
            "seed": np.repeat([0, 1] * 3, 2),
            "rec": [0.2, 0.5] * 6,
        }
    )
    r = evaluate.paired_diff(
        res, "rec", "strategy", "random", "novelty", ["family_id", "seed"], "family_id", 200, 0
    )
    assert r["mean"] == pytest.approx(0.3) and r["ci_lo"] > 0 and r["n_pairs"] == 6
    e = evaluate.paired_diff(
        res, "rec", "strategy", "random", "pattern", ["family_id", "seed"], "family_id", 200, 0
    )
    assert e["n_pairs"] == 0 and np.isnan(e["mean"])
