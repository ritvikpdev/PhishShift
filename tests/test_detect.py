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


def _signal_table(n_weeks=30, shift_from=20):
    rng = np.random.default_rng(0)
    rows = []
    for w in range(n_weeks):
        bump = 3.0 if w >= shift_from else 0.0
        for sl in ("risky", "novel", "whole"):
            for rf in ("anchor", "recent"):
                vals = {
                    s: rng.normal(1.0, 0.1) + (bump * 0.1 if sl == "novel" else 0.0)
                    for s in ("s1", "s2", "s3", "s4", "d1")
                }
                vals.update(
                    e1=0.9 - (0.2 if w >= shift_from else 0.0),
                    b1=rng.normal(0.5, 0.05),
                    b2=0.01,
                    b3=0.02,
                )
                rows.append({"week": w, "slice": sl, "reference": rf, **vals})
    return pd.DataFrame(rows)


def test_z_table_uses_reference_weeks_only():
    t = _signal_table()
    z = detect.z_table(t, list(range(12)), "week")
    ref = z.loc[:11, "z_novel_anchor_s1"]
    assert abs(ref.mean()) < 1e-9 and abs(ref.std(ddof=1) - 1) < 1e-9
    assert z.loc[25, "e1_drop"] == pytest.approx(0.2)


def test_lf_is_max_over_slices_and_references():
    t = _signal_table()
    z = detect.z_table(t, list(range(12)), "week")
    lf = detect.detector_series(z, "LF")
    novel = z[[f"z_novel_anchor_{s}" for s in detect.LF_SIGNALS]].mean(axis=1)
    assert (lf >= novel - 1e-12).all()
    assert lf.loc[25] > 3 and detect.detector_series(z, "baseline:b1").name == "baseline:b1"
    with pytest.raises(ValueError):
        detect.detector_series(z, "nope")


def test_tier_alarms_lf_and_e1_gate():
    cfg = {"detect": {"cusum_k": 0.5, "recall_drop_d": 0.05}}
    t = _signal_table()
    z = detect.z_table(t, list(range(12)), "week").loc[12:]
    lf = detect.tier_alarms(z, "LF", {"LF": 4.0}, cfg)
    assert lf.loc[20:].any() and not lf.loc[:19].any()
    gated = detect.tier_alarms(z.assign(e1_drop=0.0), "LF+E1", {"LF": 4.0}, cfg)
    assert not gated.any()
    quiet = z.assign(z_c1=0.0)
    th = {"FUSED:LF": 4.0, "FUSED:canary": 4.0}
    fused = detect.tier_alarms(quiet, "FUSED", th, cfg)
    assert fused.equals(detect.tier_alarms(quiet, "LF", {"LF": 4.0}, cfg).rename("FUSED"))
    loud = z.assign(z_c1=np.where(z.index >= 15, 3.0, 0.0))
    canary_only = detect.tier_alarms(loud, "FUSED", {"FUSED:LF": 1e9, "FUSED:canary": 4.0}, cfg)
    assert canary_only.loc[15:19].any() and not canary_only.loc[:14].any()
    assert not detect.tier_alarms(quiet, "FUSED", {"FUSED:LF": 1e9, "FUSED:canary": 1e9}, cfg).any()


def test_lead_time_finds_a_lagged_relation():
    rng = np.random.default_rng(1)
    sig = pd.Series(rng.normal(size=60))
    drop = sig.shift(2).fillna(0) + rng.normal(scale=0.2, size=60)
    out = detect.lead_time(sig, drop, max_lag=3, block=4, n_perm=200, seed=0).set_index("lag")
    assert out.loc[2, "rho"] > 0.8 and out.loc[2, "p_perm"] < 0.01
    assert abs(out.loc[0, "rho"]) < 0.4


def test_z_table_ignores_text_columns():
    t = _signal_table().assign(run_id="r", background="chronological")
    z = detect.z_table(t, list(range(12)), "week")
    assert "z_whole_anchor_s1" in z.columns and not any("run_id" in c for c in z.columns)


def test_lf_variants_and_plain_threshold():
    t = _signal_table()
    z = detect.z_table(t, list(range(12)), "week")
    for v in detect.LF_VARIANTS:
        s = detect.detector_series(z, f"lf:{v}")
        assert len(s) == len(z) and s.name == f"lf:{v}"
    cfg = {"detect": {"cusum_k": 0.5, "recall_drop_d": 0.05}}
    plain = detect.tier_alarms(z.loc[12:], "lf:no_cusum", {"lf:no_cusum": 2.0}, cfg)
    assert plain.loc[20:].sum() >= 5 and not plain.loc[:19].any()


def test_constant_signal_is_not_computable_and_never_alarms():
    flat = [pd.Series([np.nan] * 26) for _ in range(5)]
    assert not detect.computable(flat)
    h = detect.calibrate_h(flat, 0.5, 1.0)
    assert np.isnan(h)
    assert not detect.cusum_series(pd.Series([5.0] * 10), 0.5, h)["alarm"].any()
    assert detect.computable([pd.Series([np.nan, 0.3])])
