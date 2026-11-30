import numpy as np
import pandas as pd
import pytest

from src import detect


def test_null_and_zscores():
    null = detect.fit_null(pd.DataFrame({"s1": [1.0, 2.0, 3.0], "flat": [5.0, 5.0, 5.0]}))
    assert null["s1"] == (2.0, 1.0)
    z = detect.zscores({"s1": 4.0, "flat": 6.0, "other": 1.0}, null)
    assert z["s1"] == 2.0 and np.isnan(z["flat"]) and "other" not in z
    assert detect.drift_score(z, ["s1", "flat"]) == 2.0
    assert detect.lf_drift({("risky", "anchor"): 1.0, ("novel", "recent"): 3.0}) == 3.0


def test_cusum_fires_on_sustained_shift_not_on_noise():
    rng = np.random.default_rng(0)
    noise = pd.Series(rng.normal(size=26))
    assert not detect.cusum_series(noise, 0.5, 8.0)["alarm"].any()
    shift = pd.Series(np.r_[np.zeros(10), np.full(10, 1.5)])
    out = detect.cusum_series(shift, 0.5, 4.0)
    first = out["alarm"].idxmax()
    assert out["alarm"].any() and 10 <= first <= 15
    assert out.loc[first + 1, "cusum"] == pytest.approx(1.0)  # reset after the alarm, then +1.5-0.5


def test_cusum_resets_at_retrain_weeks():
    z = pd.Series([2.0, 2.0, 2.0])
    assert detect.cusum_series(z, 0.5, 100, reset_weeks=(2,))["cusum"].tolist() == [1.5, 3.0, 1.5]


@pytest.mark.parametrize("rule", ["cusum", "threshold"])
def test_calibrate_h_meets_cap_on_noise(rule):
    rng = np.random.default_rng(1)
    calib = [pd.Series(rng.normal(size=26)) for _ in range(30)]
    h = detect.calibrate_h(calib, 0.5, 1.0, rule=rule)
    assert detect._alarm_rate(calib, 0.5, h, rule) <= 1.0
    assert detect._alarm_rate(calib, 0.5, h - 0.05, rule) > 1.0  # smallest such h (within tol)
