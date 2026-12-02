import numpy as np
import pandas as pd
import pytest

from src import models, policy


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
    nan = float("nan")
    assert policy.recall_recovered(nan, 0.5, 0.9, 0.02) is None
    assert policy.recall_recovered(0.7, nan, 0.9, 0.02) is None
    assert policy.recall_recovered(0.7, 0.5, nan, 0.02) is None
    assert policy.recall_recovered(0.7, 0.5, 0.51, 0.02) is None


# --- step 13: retrain sets, budget experiments, policies -------------------------------------


def test_theme_match_needs_every_item_of_some_pattern():
    tx = [frozenset({"A", "B"}), frozenset({"A"}), frozenset({"C", "B"}), frozenset()]
    hit = policy.theme_match(tx, [frozenset({"A", "B"}), frozenset({"C"})])
    assert hit.tolist() == [True, False, True, False]
    assert not policy.theme_match(tx, [frozenset({"Z"})]).any()
    assert policy.theme_match([], [frozenset({"A"})]).size == 0


def _world(tmp_path, weeks=16, n_p=30, n_b=150, inject_from=10):
    """Weekly phishing and benign; from `inject_from` a third of phishing is a new family that
    the first model has never seen."""
    from tests.synth import phish_urls, small_cfg

    cfg = small_cfg(tmp_path)
    cfg["model"]["val_fraction"] = 0.25
    rows = []
    for t in range(weeks):  # loop over weeks
        ph = phish_urls(n_p, seed=1, start=t * n_p)
        n_new = n_p // 3 if t >= inject_from else 0
        ph = [f"https://cdn{t}-{i}.web.app/pay/{t}{i}/doc.html" for i in range(n_new)] + ph[n_new:]
        rows += [
            {"url": u, "label": 1, "t": t, "is_injected": i < n_new, "campaign_key": t * 100 + i}
            for i, u in enumerate(ph)
        ]
        rows += [
            {
                "url": f"https://www.site{i % 40}.com/news/article-{t}-{i}",
                "label": 0,
                "t": t,
                "is_injected": False,
                "campaign_key": -1,
            }
            for i in range(n_b)
        ]
    df = pd.DataFrame(rows)
    df["url_key"] = np.arange(len(df))
    df["domain_key"] = np.where(df["label"] == 0, df["url"].str.extract(r"site(\d+)")[0], -1)
    df["domain_key"] = df["domain_key"].astype(int)
    rng = np.random.default_rng(0)
    stream = df.assign(score=rng.random(len(df)), novelty=rng.random(len(df)))
    # supply: the same phishing, benign from separate (train-group) domains, as in the real runs
    ben = df["label"] == 0
    supply = df.copy()
    supply.loc[ben, "url"] = supply.loc[ben, "url"].str.replace(
        "www.site", "www.train", regex=False
    )
    supply.loc[ben, "domain_key"] += 1000
    supply.loc[ben, "url_key"] += 10**6
    model = models.train(supply[supply["t"] < 4], "logreg", cfg, seed=0)
    canary_rows = df.groupby("t").head(5)
    w = policy.World(model, "logreg", stream, supply, canary_rows)
    return w, cfg


def test_retrain_set_windows_by_label_delay(tmp_path):
    w, cfg = _world(tmp_path)
    cfg["action"].update(budget_label_weeks=1, retrain_weeks=3, theme_weight=2.0)
    extra = w.stream[w.stream["t"] == 12].head(4).assign(label=1)  # analyst labels win
    w.theme_keys = set(extra["url_key"][:2])
    rows = policy.retrain_set(w, 12, 4, extra, cfg)
    # labels chosen in 12 arrive in 13; with delay 4 the supply ends at week 9 (weeks 7 to 9)
    sup_t = w.supply.set_index("url_key").loc[rows["url_key"], "t"]
    assert set(sup_t) <= {7, 8, 9, 10, 11, 12}  # supply 7..9 + canary 10..12 + extra 12
    assert rows["url_key"].is_unique
    assert (rows.set_index("url_key").loc[extra["url_key"], "label"] == 1).all()
    assert rows["sample_weight"].sum() == len(rows) + 2  # two theme matches at weight 2
    later = policy.retrain_set(w, 12, 1, extra.iloc[:0], cfg)
    assert w.supply.set_index("url_key").loc[later["url_key"], "t"].max() == 12


def test_budget_experiment_rows_and_guard(tmp_path):
    w, cfg = _world(tmp_path)
    sets = [
        {"strategy": s, "budget": 40, "flip_rate": 0.0, "delay_weeks": 4}
        for s in ("random", "novelty")
    ]
    res = policy.budget_experiment(w, 11, sets, cfg, seed=0)
    assert list(res["strategy"]) == ["random", "novelty"]
    assert (res["labels_budget"] == 40).all()
    assert (res["labels_total"] == res["labels_budget"] + res["labels_canary"]).all()
    ok = res["recovery_defined"]
    assert (res.loc[~ok, "recall_recovered"].isna()).all()
    for c in ("recall_none", "recall_policy", "recall_oracle"):
        assert res[c].between(0, 1).all()
    # the deployed model never saw the new family; the oracle labels a week of it
    assert res["injected_recall_oracle"].iloc[0] >= res["injected_recall_none"].iloc[0]


def test_policy_schedule():
    weeks = list(range(20, 30))
    assert policy.policy_schedule("static", weeks, [], 4) == []
    assert policy.policy_schedule("weekly", weeks, [], 4) == list(range(19, 29))
    assert policy.policy_schedule("every_4_weeks", weeks, [], 4) == [19, 23, 27]
    assert policy.policy_schedule("alarm", weeks, [5, 22, 29, 40], 4) == [22]
    with pytest.raises(ValueError):
        policy.policy_schedule("never", weeks, [], 4)


def test_run_policy_counts_retrains_and_labels(tmp_path):
    w, cfg = _world(tmp_path)
    cfg["action"]["policy"].update(budget=20)
    eval_weeks = list(range(10, 16))
    static = policy.run_policy(w, "static", [], eval_weeks, cfg, 0)
    assert static["retrains"].max() == 0 and (static["labels_canary"] == 0).all()
    every = policy.run_policy(w, "every_4_weeks", [9, 13], eval_weeks, cfg, 0)
    assert every.set_index("t")["retrains"].to_dict() == {10: 1, 11: 1, 12: 1, 13: 1, 14: 2, 15: 2}
    assert every["labels_budget"].iloc[-1] == 40
    assert every["recall_fixed"].between(0, 1).all()


def test_eval_rows_shared_and_oracle_domains_kept(tmp_path):
    w, cfg = _world(tmp_path)
    cfg["action"]["eval_weeks"] = 2
    rows = w.stream[w.stream["t"].isin([12, 13])]
    b = rows[rows["label"] == 0]

    class _F:
        def __init__(self, urls, doms):
            self.train_url_keys, self.train_benign_domain_keys = set(urls), set(doms)

    policy_m = _F([rows["url_key"].iloc[0]], [b["domain_key"].iloc[0]])
    oracle = _F([rows["url_key"].iloc[1]], set(b["domain_key"]))  # the oracle saw every domain
    ev = policy._eval_rows(w, 12, cfg, [policy_m], [oracle])
    assert set(ev["t"]) == {12, 13}
    assert not ev["url_key"].isin(rows["url_key"].iloc[:2]).any()
    assert not ((ev["label"] == 0) & (ev["domain_key"] == b["domain_key"].iloc[0])).any()
    assert (ev["label"] == 0).sum() > 0  # oracle domains are not dropped


def test_budget_experiment_reports_matched_fpr_view(tmp_path):
    w, cfg = _world(tmp_path, n_b=400)
    sets = [{"strategy": "random", "budget": 10, "flip_rate": 0.0, "delay_weeks": 4}]
    res = policy.budget_experiment(w, 11, sets, cfg, seed=0)
    cols = ["recall_1fpr_none", "recall_1fpr_policy", "recall_1fpr_oracle"]
    assert res[cols].stack().between(0, 1).all() and res["eval_benign"].iloc[0] >= 100
    assert {"recall_recovered_1fpr", "recovery_defined_1fpr"} <= set(res.columns)


def test_chrono_alarms_keep_week_order_across_workers(monkeypatch):
    from joblib import parallel_backend

    from scripts import run_13_action as r13

    monkeypatch.setattr(
        r13, "chrono_alarm", lambda setup, cache, world, pos, wk, sets, cfg: ([wk], [wk * 10])
    )
    weeks = [202513, 202514, 202515, 202520, 202521]
    with parallel_backend("threading"):
        out = r13.chrono_alarms(None, None, None, {}, weeks, None, {"compute": {"alarm_jobs": 2}})
    assert [r for r, _ in out] == [[w] for w in weeks]
    assert [t for _, t in out] == [[w * 10] for w in weeks]
    assert r13.chrono_alarms(None, None, None, {}, [], None, {"compute": {"alarm_jobs": 2}}) == []
