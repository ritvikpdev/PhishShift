import numpy as np
import pandas as pd

from src import decay, models
from tests.synth import phish_urls, small_cfg
from tests.test_models import _training


def _later(n_weeks=4, drift_from=2):
    """Monitored weeks; from `drift_from` on, phishing copies the benign URL pattern (missed)."""
    rows = []
    for w in range(n_weeks):
        ph = phish_urls(20, seed=50 + w)
        if w >= drift_from:
            ph = [
                f"https://www.site{i % 90}.com/news/article-{9000 + 20 * w + i}" for i in range(20)
            ]
        rows += [
            {"week": w, "url": u, "label": 1, "campaign_key": 1000 * w + i, "domain_key": -1}
            for i, u in enumerate(ph)
        ]
        rows += [
            {
                "week": w,
                "url": f"https://www.site{200 + i}.com/docs/page-{w}-{i}",
                "label": 0,
                "campaign_key": -1,
                "domain_key": 500 + i,
            }
            for i in range(40)
        ]
    df = pd.DataFrame(rows)
    return df.assign(url_key=np.arange(10_000, 10_000 + len(df)))


def test_weekly_metrics_show_decay_with_cis(tmp_path):
    m = models.train(_training(), "logreg", small_cfg(tmp_path), seed=0)
    w = decay.weekly_metrics(m, _later(), "week", 0.01, n_boot=100, seed=0)
    assert w["week"].tolist() == [0, 1, 2, 3]
    assert (w["ci_lo"] <= w["recall_fixed"]).all() and (w["recall_fixed"] <= w["ci_hi"]).all()
    assert w.loc[:1, "recall_fixed"].min() > w.loc[2:, "recall_fixed"].max()
    assert (w["n_phish"] == 20).all()


def test_h1_supported_only_when_recall_drops(tmp_path):
    m = models.train(_training(), "logreg", small_cfg(tmp_path), seed=0)
    later = _later()
    drop = decay.h1_statistic(m, later[later["week"] >= 2], n_boot=200, seed=0)
    assert drop["supported"] and drop["value"] > 0.5 and drop["ci_lo"] > 0
    steady = decay.h1_statistic(m, later[later["week"] < 2], n_boot=200, seed=0)
    assert not steady["supported"]
    assert drop["r_val"] == m.r_val
