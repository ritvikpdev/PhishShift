"""What to label and when to retrain (design 4.7).

Budget experiments and retraining policies work on a `World`: one stream on a positional week axis
`t` (so stationary synthetic weeks and ISO week keys behave alike), the labeled training supply,
the canary-labeled rows, and the URLs that match an active theme. Week arithmetic: labels chosen
in week s arrive in s + `budget_label_weeks`; that retrain uses the supply of the last
`retrain_weeks` weeks whose labels have arrived (label delay) plus the canary labels of the last
`retrain_weeks` weeks; recall is measured on the next `eval_weeks` weeks.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src import metrics, models
from src.log import get_logger

log = get_logger("policy")
STRATEGIES = ("random", "uncertainty", "novelty", "pattern", "mixed")
POLICIES = ("static", "weekly", "every_4_weeks", "alarm")
TRAIN_COLS = ["url_key", "url", "label", "campaign_key", "domain_key"]


@dataclass
class World:
    """Inputs of budget and policy retrains, on the positional week axis `t`.

    stream: labeled monitored rows (TRAIN_COLS, t, score, novelty; optionally is_injected).
    supply: labeled training-view rows (TRAIN_COLS, t): train-group benign and feed phishing.
    canary: the monitored rows the canary labels (TRAIN_COLS, t); labels arrive the same week.
    theme_keys: url_keys matching an active theme (weighted `theme_weight`; `pattern` strategy).
    """

    model: models.TrainedModel
    kind: str
    stream: pd.DataFrame
    supply: pd.DataFrame
    canary: pd.DataFrame
    theme_keys: set = field(default_factory=set)


def _ranked(candidates: pd.DataFrame, strategy: str, threshold: float) -> np.ndarray:
    """Candidate positions, best first, for a targeted strategy."""
    if strategy == "uncertainty":  # closest to the decision threshold
        return np.argsort(np.abs(candidates["score"].to_numpy() - threshold), kind="stable")
    if strategy == "novelty":
        return np.argsort(-candidates["novelty"].to_numpy(), kind="stable")
    if strategy == "pattern":  # rows matching an active theme first, then by novelty
        key = np.lexsort(
            (-candidates["novelty"].to_numpy(), ~candidates["theme_match"].to_numpy(bool))
        )
        return key
    raise ValueError(f"unknown strategy {strategy!r}")


def select(candidates, strategy, budget, random_share, model, ref, themes, seed) -> pd.Index:
    """Index of `budget` candidates to label (design 4.7).

    `candidates` carries per-row `score`, `novelty` and `theme_match` (from the cached rows and the
    active themes). Targeted strategies spend `random_share` of the budget uniformly at random and
    the rest on their ranking: uncertainty = closest to `model.threshold`, novelty = highest
    novelty, pattern = theme matches first, mixed = half novelty and half uncertainty.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    rng = np.random.default_rng(seed)
    n = min(budget, len(candidates))
    if strategy == "random":
        return candidates.index[np.sort(rng.choice(len(candidates), size=n, replace=False))]
    n_rand = int(round(random_share * n))
    targeted = n - n_rand
    t = model.threshold
    if strategy == "mixed":
        order = [_ranked(candidates, "novelty", t), _ranked(candidates, "uncertainty", t)]
        quotas = [targeted // 2, targeted - targeted // 2]
    else:
        order, quotas = [_ranked(candidates, strategy, t)], [targeted]
    taken = np.zeros(len(candidates), dtype=bool)
    for ranking, q in zip(order, quotas, strict=True):  # loop over sub-strategies
        free = ranking[~taken[ranking]][:q]
        taken[free] = True
    rest = np.flatnonzero(~taken)
    taken[rng.choice(rest, size=min(n_rand, len(rest)), replace=False)] = True
    return candidates.index[np.flatnonzero(taken)]


def simulate_labels(df: pd.DataFrame, flip_rate: float, seed: int) -> pd.DataFrame:
    """Analyst labels: `label_observed` is `label` flipped with probability `flip_rate`."""
    rng = np.random.default_rng(seed)
    flip = rng.random(len(df)) < flip_rate
    return df.assign(label_observed=np.where(flip, 1 - df["label"], df["label"]).astype("int8"))


def theme_match(tx: list[frozenset], itemsets) -> np.ndarray:
    """True for transactions that contain every item of at least one itemset (a significant
    pattern of an active theme)."""
    from src.explain import _one_hot

    out = np.zeros(len(tx), dtype=bool)
    if not tx:
        return out
    m, items = _one_hot(tx)
    col = {it: j for j, it in enumerate(items)}
    for s in itemsets:  # loop over patterns (few after FDR)
        idx = [col[i] for i in s if i in col]
        if s and len(idx) == len(s):
            out |= np.asarray(m[:, idx].sum(axis=1)).ravel() == len(idx)
    return out


def retrain_set(
    world: World, select_t: int, delay: int, extra: pd.DataFrame, cfg: dict
) -> pd.DataFrame:
    """Training rows of a retrain whose labels were chosen in week `select_t`: supply of the last
    `retrain_weeks` labeled weeks (labels `delay` weeks late), canary labels of the last
    `retrain_weeks` weeks, and `extra` (budget labels; they win over duplicates). Adds
    `sample_weight` (`theme_weight` for rows matching an active theme, else 1)."""
    a = cfg["action"]
    arrive = select_t + a["budget_label_weeks"]
    last = arrive - delay
    sup = world.supply[world.supply["t"].between(last - a["retrain_weeks"] + 1, last)]
    can = world.canary[world.canary["t"].between(arrive - a["retrain_weeks"], arrive - 1)]
    df = pd.concat(
        [sup[TRAIN_COLS], can[TRAIN_COLS], extra[TRAIN_COLS]], ignore_index=True
    ).drop_duplicates("url_key", keep="last")
    weight = np.where(df["url_key"].isin(world.theme_keys), a["theme_weight"], 1.0)
    return df.assign(sample_weight=weight).reset_index(drop=True)


def _eval_rows(world: World, arrive: int, cfg: dict, trained: list, oracles: list) -> pd.DataFrame:
    """Rows of the `eval_weeks` weeks from `arrive`, the same for every compared model: minus
    every URL any model trained on, and benign rows from any benign domain a non-oracle model
    trained on. The oracle labels a whole week, which covers nearly every eval domain; it keeps
    that advantage (an upper bound), so recovery against it is conservative."""
    t = world.stream["t"]
    rows = world.stream[(t >= arrive) & (t < arrive + cfg["action"]["eval_weeks"])]
    seen = set().union(*(m.train_url_keys for m in [*trained, *oracles]))
    doms = set().union(*(m.train_benign_domain_keys for m in trained))
    drop = rows["url_key"].isin(seen) | ((rows["label"] == 0) & rows["domain_key"].isin(doms))
    return rows[~drop]


def _recalls(m: models.TrainedModel, rows: pd.DataFrame, fpr: float) -> tuple[float, float, float]:
    """(recall at the model's fixed threshold, recall on injected rows, recall at `fpr` set on
    these benign rows: the matched false-alarm view). NaN where rows are missing; the matched view
    needs at least 1 / `fpr` benign rows."""
    nan = float("nan")
    if rows.empty:
        return nan, nan, nan
    y, s = rows["label"].to_numpy(), models.score(m, rows)
    ph = y == 1
    inj = ph & rows["is_injected"].to_numpy(bool) if "is_injected" in rows else np.zeros_like(ph)
    fixed = float((s[ph] > m.threshold).mean()) if ph.any() else nan
    injected = float((s[inj] > m.threshold).mean()) if inj.any() else nan
    matched = metrics.recall_at_fpr(y, s, fpr) if (y == 0).sum() >= 1 / fpr and ph.any() else nan
    return fixed, injected, float(matched)


def budget_experiment(world, select_t, settings, cfg, seed) -> pd.DataFrame:
    """Each setting (strategy, budget, flip_rate, delay_weeks) labels candidates of week
    `select_t` and retrains; compared with no retrain, a retrain on supply and canary labels
    only, and the oracle (every candidate labeled), on the same evaluation rows (design 4.7)."""
    a = cfg["action"]
    cand = world.stream[world.stream["t"] == select_t]
    cand = cand.assign(theme_match=cand["url_key"].isin(world.theme_keys))
    trained: dict[tuple, models.TrainedModel] = {}
    meta: dict[tuple, dict] = {}

    def fit(key: tuple, extra: pd.DataFrame, delay: int) -> None:
        if key not in trained:
            rows = retrain_set(world, select_t, delay, extra, cfg)
            trained[key] = models.train(rows, world.kind, cfg, seed)
            meta[key] = {
                "train_rows": int(len(rows)),
                "labels_canary": int(rows["url_key"].isin(world.canary["url_key"]).sum()),
            }

    for st in settings:  # loop over settings: one retrain each
        d = st["delay_weeks"]
        fit(("oracle", d), cand, d)
        fit(("supply", d), cand.iloc[:0], d)
        pick = select(
            cand, st["strategy"], st["budget"], a["random_share"], world.model, None, None, seed
        )
        lab = simulate_labels(cand.loc[pick], st["flip_rate"], seed)
        key = ("policy", st["strategy"], st["budget"], st["flip_rate"], d)
        fit(key, lab.assign(label=lab["label_observed"]), d)
        meta[key] |= {
            "labels_budget": int(len(lab)),
            "phish_labeled": int(lab["label"].sum()),
            "theme_labeled": int(lab["theme_match"].sum()),
            "injected_labeled": int(lab["is_injected"].sum()) if "is_injected" in lab else 0,
        }
    arrive = select_t + a["budget_label_weeks"]
    oracles = [m for k, m in trained.items() if k[0] == "oracle"]
    others = [world.model, *(m for k, m in trained.items() if k[0] != "oracle")]
    ev = _eval_rows(world, arrive, cfg, others, oracles)
    fpr = cfg["model"]["fpr"]
    r = {k: _recalls(m, ev, fpr) for k, m in trained.items()}
    r_none = _recalls(world.model, ev, fpr)
    gap = a["min_recovery_gap"]
    out = []
    for st in settings:  # loop over settings
        d = st["delay_weeks"]
        key = ("policy", st["strategy"], st["budget"], st["flip_rate"], d)
        orc, sup, pol = r[("oracle", d)], r[("supply", d)], r[key]
        rec = recall_recovered(pol[0], r_none[0], orc[0], gap)
        rec_m = recall_recovered(pol[2], r_none[2], orc[2], gap)
        out.append(
            {
                **st,
                "seed": seed,
                "random_share": a["random_share"],
                **meta[key],
                "labels_total": meta[key]["labels_budget"] + meta[key]["labels_canary"],
                "eval_phish": int((ev["label"] == 1).sum()),
                "eval_benign": int((ev["label"] == 0).sum()),
                "eval_injected": int(ev["is_injected"].sum()) if "is_injected" in ev else 0,
                "recall_none": r_none[0],
                "recall_supply": sup[0],
                "recall_policy": pol[0],
                "recall_oracle": orc[0],
                "injected_recall_none": r_none[1],
                "injected_recall_policy": pol[1],
                "injected_recall_oracle": orc[1],
                "recall_recovered": rec,
                "recovery_defined": rec is not None,
                "recall_1fpr_none": r_none[2],
                "recall_1fpr_supply": sup[2],
                "recall_1fpr_policy": pol[2],
                "recall_1fpr_oracle": orc[2],
                "recall_recovered_1fpr": rec_m,
                "recovery_defined_1fpr": rec_m is not None,
            }
        )
    return pd.DataFrame(out)


def recall_recovered(
    r_policy: float, r_none: float, r_oracle: float, min_gap: float
) -> float | None:
    """(R_policy - R_none) / (R_oracle - R_none); None when the oracle gap is below `min_gap` or
    any recall is missing (NaN)."""
    gap = r_oracle - r_none
    if not gap >= min_gap or np.isnan(r_policy):
        return None
    return float((r_policy - r_none) / gap)


def policy_schedule(name: str, weeks: list[int], alarm_weeks: list[int], every: int) -> list[int]:
    """Selection weeks of a retraining policy over the monitored weeks `weeks` (positions): a
    retrain chosen in week s serves from s + `budget_label_weeks`."""
    if name not in POLICIES:
        raise ValueError(f"unknown policy {name!r}")
    first = weeks[0] - 1
    if name == "static":
        return []
    if name == "weekly":
        return [first, *weeks[:-1]]
    if name == "every_4_weeks":
        return list(range(first, weeks[-1], every))
    return [w for w in alarm_weeks if first <= w < weeks[-1]]


def run_policy(world, name, select_weeks, eval_weeks, cfg, seed) -> pd.DataFrame:
    """Weekly recall and FPR at the fixed threshold of the model in force under a retraining
    policy: each selection week buys `action.policy.budget` labels (`action.policy.strategy`)
    and retrains (design 4.7, chronological). Rows: one per evaluation week."""
    a, p = cfg["action"], cfg["action"]["policy"]
    delay = cfg["study"]["label_delay_weeks"]
    pending = sorted((s + a["budget_label_weeks"], s) for s in select_weeks)
    model, retrains, labels = world.model, 0, 0
    out = []
    for t in eval_weeks:  # loop over weeks
        while pending and pending[0][0] <= t:  # retrains whose labels have arrived by week t
            _, s = pending.pop(0)
            cand = world.stream[world.stream["t"] == s]
            pick = select(
                cand, p["strategy"], p["budget"], a["random_share"], model, None, None, seed + s
            )
            lab = simulate_labels(cand.loc[pick], 0.0, seed + s)
            rows = retrain_set(world, s, delay, lab.assign(label=lab["label_observed"]), cfg)
            model = models.train(rows, world.kind, cfg, seed)
            retrains, labels = retrains + 1, labels + len(lab)
        week = models.exclude_seen(world.stream[world.stream["t"] == t], model)
        y = week["label"].to_numpy()
        sc = models.score(model, week) if len(week) else np.array([])
        pred = sc > model.threshold
        out.append(
            {
                "policy": name,
                "t": int(t),
                "recall_fixed": float(pred[y == 1].mean()) if (y == 1).any() else float("nan"),
                "fpr_fixed": float(pred[y == 0].mean()) if (y == 0).any() else float("nan"),
                "recall_at_1fpr": float(metrics.recall_at_fpr(y, sc, cfg["model"]["fpr"]))
                if (y == 0).sum() >= 1 / cfg["model"]["fpr"] and (y == 1).any()
                else float("nan"),
                "n_phish": int((y == 1).sum()),
                "n_benign": int((y == 0).sum()),
                "retrains": retrains,
                "labels_budget": labels,
                "labels_canary": 0 if name == "static" else int((world.canary["t"] <= t).sum()),
            }
        )
    log.info("policy %s: %d retrains, %d budget labels", name, retrains, labels)
    return pd.DataFrame(out)
