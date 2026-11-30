"""Drift injection (design 4.8)."""

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.cluster import MiniBatchKMeans
from sklearn.preprocessing import normalize

from src.features import HashedNgrams
from src.log import get_logger

log = get_logger("inject")


def family_matrix(urls: pd.Series, cfg_features: dict) -> sparse.csr_matrix:
    """L2-normalised hashed char n-gram TF-IDF of `urls` (IDF fitted on these URLs)."""
    h = HashedNgrams(
        cfg_features["hash_features"], tuple(cfg_features["char_ngrams"]), use_idf=True
    )
    return normalize(h.fit(urls).transform(urls))


def global_families(phish: pd.DataFrame, k: int, seed: int, cfg_features: dict) -> pd.Series:
    """Family id per phishing URL: MiniBatchKMeans with `k` clusters over all phishing URLs."""
    X = family_matrix(phish["url"], cfg_features)  # noqa: N806
    km = MiniBatchKMeans(n_clusters=k, random_state=seed, n_init=3, batch_size=4096).fit(X)
    log.info("global families: %d URLs, k=%d", len(phish), k)
    return pd.Series(km.labels_, index=phish.index, name="family_id")


def pick_families(
    fam: pd.Series, weeks: pd.Series, n: int, min_size: int, seed: int, max_share: float = 1.0
) -> list[int]:
    """`n` families chosen at random (seeded) among those with at least `min_size` URLs and at
    most `max_share` of all URLs (a catch-all cluster is not an attack family).

    `weeks` (week per URL) is used for the log only: how many weeks each picked family spans.
    """
    sizes = fam.value_counts()
    ok = (sizes >= min_size) & (sizes <= max_share * len(fam))
    eligible = np.sort(sizes[ok].index.to_numpy())
    if len(eligible) < n:
        log.warning("only %d families have %d+ URLs; using all of them", len(eligible), min_size)
        return eligible.tolist()
    picked = np.sort(np.random.default_rng(seed).choice(eligible, size=n, replace=False)).tolist()
    spans = weeks.groupby(fam).nunique().reindex(picked).to_dict()
    log.info("picked families %s (weeks spanned %s)", picked, spans)
    return picked


def schedule(kind: str, rate: float, cfg: dict) -> pd.Series:
    """Injection rate per monitored week (1-based), from `inject.schedules[kind]`.

    Onset at `inject.onset_monitor_week`. Step: `rate` for `weeks` weeks. Ramp: rate * i / weeks for
    the i-th injected week (1..weeks), so the full rate is reached in the last week.
    """
    inj = cfg["inject"]
    sch = inj["schedules"][kind]
    n = cfg["layout"]["monitor_weeks"]
    onset = inj["onset_monitor_week"]
    out = pd.Series(0.0, index=pd.RangeIndex(1, n + 1, name="monitor_week"))
    for i in range(sch["weeks"]):  # loop over injected weeks
        w = onset + i
        if w > n:
            break
        out[w] = rate if sch["shape"] == "step" else rate * (i + 1) / sch["weeks"]
    return out


def inject(
    stream: pd.DataFrame,
    donors: pd.DataFrame,
    kind: str,
    rate: float,
    onset: int,
    cfg: dict,
    seed: int,
) -> pd.DataFrame:
    """Replace a share of each week's phishing rows with donor URLs (design 4.8).

    `stream`: monitored weeks with `synthetic_week` and `label`; `onset`: synthetic week of the
    first injected week. Per week, round(rate x phishing rows) phishing rows (chosen at random) are
    replaced by donors drawn without replacement across the run; totals are unchanged. For
    `kind="benign"`, the share applies to benign rows and `donors` are benign URLs. Adds
    `is_injected`.
    """
    rates = schedule(kind, rate, cfg)
    target = 0 if kind == "benign" else 1
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(donors))
    used = 0
    out = stream.reset_index(drop=True)
    if "is_injected" not in out.columns:
        out = out.assign(is_injected=False)
    keep_cols = [c for c in out.columns if c != "is_injected"]
    pieces = []
    for mw, r in rates.items():  # loop over monitored weeks
        if r <= 0:
            continue
        week = onset + mw - cfg["inject"]["onset_monitor_week"]
        free = (out["synthetic_week"] == week) & (out["label"] == target) & ~out["is_injected"]
        pool = out.index[free].to_numpy()
        k = int(round(r * len(pool)))
        if k == 0:
            continue
        if used + k > len(donors):
            raise ValueError(f"donor pool exhausted: need {used + k}, have {len(donors)}")
        swap = rng.choice(pool, size=k, replace=False)
        new = donors.iloc[order[used : used + k]].reset_index(drop=True)
        used += k
        rep = out.loc[swap, keep_cols].reset_index(drop=True).copy()
        for c in ("url_key", "url", "campaign_key", "domain_key"):
            if c in new.columns and c in rep.columns:
                rep[c] = new[c].to_numpy()
        rep["is_injected"] = True
        out = out.drop(index=swap)
        pieces.append(rep)
    out = pd.concat([out, *pieces], ignore_index=True)
    return out.sort_values(["synthetic_week", "url_key"], kind="stable").reset_index(drop=True)


def detection(alarms: pd.Series, onset: int, horizon: int) -> dict:
    """First alarm in [onset, onset + horizon]: detected, delay (weeks after onset), censored
    delay (delay if detected, else horizon + 1), and the number of alarms before onset."""
    weeks = alarms.index[alarms.to_numpy(dtype=bool)]
    inside = [w for w in weeks if onset <= w <= onset + horizon]
    delay = int(inside[0] - onset) if inside else None
    return {
        "detected": delay is not None,
        "delay_weeks": delay,
        "censored_delay": delay if delay is not None else horizon + 1,
        "pre_onset_alarms": int(sum(w < onset for w in weeks)),
    }
