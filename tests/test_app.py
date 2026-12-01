"""The demo app runs offline on a tiny synthetic bundle (no URLs, no network)."""

import json

import pandas as pd
import pytest

from src.config import REPO_ROOT

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest


def _bundle(d):
    (d / "figures").mkdir(parents=True)
    meta = {
        "provenance": {
            "status": "provisional",
            "source": "test",
            "n_crawls": 1,
            "n_crawls_window": 2,
        },
        "commit": "0123456789abcdef",
        "best_baseline": "baseline:b3",
        "lf_threshold": 1.5,
        "cap_per_26_weeks": 1,
        "ratio": "1:100",
        "best_baseline_short": "B3",
        "fpr_target": 0.01,
        "fpr_median_unseen": 0.2,
        "train_weeks": 8,
        "ref_weeks": 12,
        "first_cusum_week": "2025-01-06",
        "lead_time": {
            "LF": {"lag": 1, "rho": 0.1, "p": 0.5},
            "B3": {"lag": 0, "rho": 0.4, "p": 0.02},
        },
    }
    (d / "meta.json").write_text(json.dumps(meta))
    pd.DataFrame(
        {
            "hypothesis": ["H1", "H2 (all baselines)"],
            "statistic": ["s", "t"],
            "value": [0.1, None],
            "ci_lo": [0.0, None],
            "ci_hi": [0.2, None],
            "supported": [True, False],
            "notes": ["provisional", "provisional"],
        }
    ).to_csv(d / "hypotheses.csv", index=False)
    pd.DataFrame(
        {
            "week_key": [202501, 202502, 202503],
            "week_start": ["2024-12-30", "2025-01-06", "2025-01-13"],
            "recall_fixed": [0.9, 0.8, 0.7],
            "ci_lo": [0.8, 0.7, 0.6],
            "ci_hi": [1.0, 0.9, 0.8],
            "fpr_fixed": [0.01] * 3,
            "n_phish": [100] * 3,
            "n_benign": [1000] * 3,
            "lf_cusum": [0.0, 1.0, 2.0],
            "lf_alarm": [False, False, True],
            "lf_threshold": [1.5] * 3,
        }
    ).to_csv(d / "timeline.csv", index=False)
    pd.DataFrame(
        {
            "grid": ["core"],
            "versus": ["baseline:b3"],
            "mean": [0.5],
            "ci_lo": [-0.1],
            "ci_hi": [1.0],
            "n_pairs": [10],
            "lf_better": [False],
        }
    ).to_csv(d / "h2.csv", index=False)
    pd.DataFrame(
        {
            "detector": ["LF", "LF", "baseline:b3", "baseline:b3"],
            "injection_type": ["step"] * 4,
            "rate": [0.1, 0.4, 0.1, 0.4],
            "power": [0.5, 1.0, 0.4, 0.9],
            "censored_delay": [2.0, 0.5, 2.5, 1.0],
            "runs": [3] * 4,
        }
    ).to_csv(d / "power.csv", index=False)
    pd.DataFrame(
        {
            "family_id": [1, 2],
            "rate": [0.1, 0.4],
            "seed": [0, 0],
            "lf_alarm": [True, True],
            "alarm_week": [26, 25],
            "themes": [1, 2],
            "best_theme_items": ["TLD=xyz", "KW=login"],
            "best_theme_precision": [0.9, 0.6],
            "recovered": [True, False],
            "signature": ["a", "b"],
        }
    ).to_csv(d / "themes.csv", index=False)
    pd.DataFrame({"policy": ["static"], "recall_mean": [0.9], "benign_per_week": [1000]}).to_csv(
        d / "policies.csv", index=False
    )
    pd.DataFrame(
        {"key": ["H1"], "claim": ["decay"], "verdict": ["supported"], "caveat": ["main run"]}
    ).to_csv(d / "headline.csv", index=False)
    pd.DataFrame({"term": ["LF"], "meaning": ["label-free"]}).to_csv(
        d / "glossary.csv", index=False
    )
    pd.DataFrame(
        {
            "alarm_week": [202503],
            "theme_rank": [1],
            "items": ["TLD=xyz"],
            "n_urls": [40],
            "share_of_slice": [0.2],
            "phish_share": [0.9],
            "missed_phish_share": [0.3],
        }
    ).to_csv(d / "real_alarm_themes.csv", index=False)


def test_demo_app_runs_on_a_synthetic_bundle(tmp_path, monkeypatch):
    _bundle(tmp_path)
    monkeypatch.setenv("PHISHSHIFT_DEMO_DIR", str(tmp_path))
    at = AppTest.from_file(str(REPO_ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.tabs) == 5
    assert "Provisional" in at.warning[0].value
    at.radio[0].set_value("step").run()
    assert not at.exception
    assert any("TLD=xyz" in str(df.value) for df in at.dataframe)  # real-alarm themes shown


def test_demo_app_explains_a_missing_bundle(tmp_path, monkeypatch):
    monkeypatch.setenv("PHISHSHIFT_DEMO_DIR", str(tmp_path / "none"))
    at = AppTest.from_file(str(REPO_ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception and "No demo bundle" in at.error[0].value
