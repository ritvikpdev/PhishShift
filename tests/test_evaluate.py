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


def test_hypothesis_report_reads_present_files(tmp_path):
    import json

    prov = {"provenance": {"status": "provisional"}}
    h1 = {"value": 0.1, "ci_lo": 0.05, "ci_hi": 0.15, "supported": True}
    (tmp_path / "hypothesis_h1.json").write_text(
        json.dumps(prov | {"primary": "realistic logreg", "h1": {"realistic logreg": h1}})
    )
    h2 = {
        "baseline": "baseline:b1",
        "mean": 2.0,
        "ci_lo": 0.5,
        "ci_hi": 3.0,
        "p_holm": 0.01,
        "lf_better": True,
    }
    (tmp_path / "hypothesis_h2.json").write_text(
        json.dumps(prov | {"h2": [h2], "h2_supported": True, "runs": 240})
    )
    (tmp_path / "hypothesis_h4_themes.json").write_text(
        json.dumps(
            {
                "benign_status": "provisional",
                "recovery_all": 0.5,
                "target": 0.8,
                "runs": 90,
                "h4_themes_supported": False,
            }
        )
    )
    rep = evaluate.hypothesis_report(tmp_path)
    assert list(rep["hypothesis"]) == ["H1", "H2", "H2 (all baselines)", "H4 (themes)"]
    assert rep["supported"].tolist() == [True, True, True, False]
    assert rep["notes"].str.startswith("provisional").all()
    assert rep.loc[0, "value"] == pytest.approx(0.1)
    assert evaluate.hypothesis_report(tmp_path / "missing").empty


def test_h2_verdict_excludes_baselines_without_a_threshold():
    t = pd.DataFrame({"baseline": ["baseline:b1", "baseline:s2"], "lf_better": [True, True]})
    out, ok = evaluate.h2_verdict(t, {"baseline:b1": 2.0, "baseline:s2": float("nan")})
    assert out["computable"].tolist() == [True, False] and ok
    t2 = t.assign(lf_better=[False, True])
    assert not evaluate.h2_verdict(t2, {"baseline:b1": 2.0, "baseline:s2": float("nan")})[1]
    assert not evaluate.h2_verdict(t.iloc[1:], {"baseline:s2": float("nan")})[1]  # none left


def test_hypothesis_report_marks_excluded_baselines(tmp_path):
    import json

    prov = {"provenance": {"status": "provisional"}}
    rows = [
        {
            "baseline": b,
            "mean": 2.0,
            "ci_lo": 0.5,
            "ci_hi": 3.0,
            "p_holm": 0.01,
            "lf_better": True,
            "computable": c,
        }
        for b, c in (("baseline:b1", True), ("baseline:s2", False))
    ]
    (tmp_path / "hypothesis_h2.json").write_text(
        json.dumps(prov | {"h2": rows, "h2_supported": True, "runs": 240})
    )
    rep = evaluate.hypothesis_report(tmp_path).set_index("statistic")
    s2 = rep.loc["baseline:s2 minus LF censored delay (weeks)"]
    assert not s2["supported"] and "excluded" in s2["notes"]
    assert "excluded (constant on the null): baseline:s2" in rep.iloc[-1]["notes"]
