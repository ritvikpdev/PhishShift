import numpy as np
import pandas as pd
import pytest

from src import inject
from src.config import load_config


@pytest.fixture
def cfg():
    return load_config()


def test_schedules(cfg):
    step = inject.schedule("step", 0.4, cfg)
    onset = cfg["inject"]["onset_monitor_week"]
    assert (
        step[onset] == 0.4
        and step[onset - 1] == 0
        and step[onset + 7] == 0.4
        and step[onset + 8] == 0
    )
    ramp = inject.schedule("ramp", 0.4, cfg)
    assert ramp[onset] == pytest.approx(0.05) and ramp[onset + 7] == pytest.approx(0.4)
    slow = inject.schedule("slow", 0.2, cfg)
    assert slow[onset + 15] == pytest.approx(0.2) and (slow > 0).sum() == 16
    assert len(step) == cfg["layout"]["monitor_weeks"]


def _stream(weeks=range(21, 47), n_phish=10, n_benign=50):
    rows = []
    for w in weeks:
        rows += [
            {
                "synthetic_week": w,
                "url_key": 10_000 * w + i,
                "url": f"p{w}-{i}",
                "label": 1,
                "campaign_key": w * 100 + i,
                "domain_key": -1,
            }
            for i in range(n_phish)
        ]
        rows += [
            {
                "synthetic_week": w,
                "url_key": 10_000 * w + 500 + i,
                "url": f"b{w}-{i}",
                "label": 0,
                "campaign_key": None,
                "domain_key": i,
            }
            for i in range(n_benign)
        ]
    return pd.DataFrame(rows)


def _donors(n=200):
    return pd.DataFrame(
        {
            "url_key": np.arange(900_000, 900_000 + n),
            "url": [f"d{i}" for i in range(n)],
            "label": 1,
            "campaign_key": np.arange(n) + 5_000_000,
            "domain_key": -1,
        }
    )


def test_inject_replaces_share_and_keeps_totals(cfg):
    s = _stream()
    onset = 20 + cfg["inject"]["onset_monitor_week"]  # synthetic week of monitored week `onset`
    out = inject.inject(s, _donors(), "step", 0.4, onset, cfg, seed=0)
    assert len(out) == len(s)
    per = out.groupby("synthetic_week").agg(inj=("is_injected", "sum"), phish=("label", "sum"))
    assert (per.loc[onset : onset + 7, "inj"] == 4).all() and per.loc[: onset - 1, "inj"].sum() == 0
    assert (per["phish"] == 10).all()  # totals unchanged
    inj = out[out["is_injected"]]
    assert inj["url_key"].is_unique and inj["url_key"].min() >= 900_000  # donors, no reuse


def test_inject_raises_when_donors_run_out(cfg):
    with pytest.raises(ValueError, match="exhausted"):
        inject.inject(_stream(), _donors(5), "step", 0.4, 25, cfg, seed=0)


def test_detection_censoring():
    alarms = pd.Series([False, True, False, False, True, False], index=[10, 11, 12, 13, 14, 15])
    d = inject.detection(alarms, onset=12, horizon=4)
    assert d == {"detected": True, "delay_weeks": 2, "censored_delay": 2, "pre_onset_alarms": 1}
    none = inject.detection(alarms & False, onset=12, horizon=4)
    assert none["censored_delay"] == 5 and not none["detected"]
