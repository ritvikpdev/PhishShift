"""Walking skeleton (design step 2): every stage once, minimally, end to end on 16 weeks.

Layout (config `skeleton`): train weeks (anchor), reference weeks (null), monitored weeks. Doubles
as the integration test; later steps replace skeleton bodies but must keep this running.
"""

import copy
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from src import (
    campaigns,
    detect,
    explain,
    features,
    metrics,
    models,
    patterns,
    policy,
    radar,
    streams,
    timeline,
    warehouse,
)
from src.gitrepo import commits
from src.log import get_logger
from src.url_parser import canonicalize

log = get_logger("skeleton")
MODE = "realistic"
SIGNALS = ("s1", "b1")


def skeleton_config(cfg: dict) -> dict:
    """Config with the realistic mode scaled to the skeleton's phishing volume (ratio unchanged)."""
    out = copy.deepcopy(cfg)
    out["modes"][MODE]["phish_per_week"] = cfg["skeleton"]["phish_per_week"]
    return out


def phishing_weeks(cfg: dict, feed_repo: str | Path, feed_path: str) -> pd.DataFrame:
    """Harmonised snapshots -> timeline -> canonical URLs -> exact dedupe -> locked campaigns."""
    sk, ph, c = cfg["skeleton"], cfg["phishing"], cfg["campaigns"]
    start = pd.Timestamp(cfg["study"]["start"], tz="UTC")
    end = start + pd.Timedelta(weeks=sk["weeks"])
    tol = pd.Timedelta(minutes=ph["snapshot_tolerance_min"])
    log_ = commits(feed_repo, feed_path)
    log_ = log_[(log_["committed_at"] >= start - tol) & (log_["committed_at"] < end)]
    snaps = timeline.select_snapshots(log_, ph["snapshot_hours_utc"], ph["snapshot_tolerance_min"])
    tl = timeline.build_timeline(feed_repo, feed_path, snaps)
    tl["url"] = tl["url_raw"].map(canonicalize)
    bad = tl["url"].isna()
    log.info("canonicalize: %d in, %d dropped (unparsable or no host)", len(tl), bad.sum())
    tl = tl[~bad]
    tl = tl.groupby("url", as_index=False).agg(
        first_seen=("first_seen", "min"),
        last_seen=("last_seen", "max"),
        n_snapshots=("n_snapshots", "sum"),
    )
    inside = (tl["first_seen"] >= start) & (tl["first_seen"] < end)
    log.info(
        "window: %d in, %d dropped (first seen outside the skeleton weeks)",
        len(tl),
        (~inside).sum(),
    )
    tl = tl[inside].reset_index(drop=True)
    tl["campaign"] = campaigns.campaign_groups(
        tl["url"], c["shingle"], c["jaccard"], c["num_perm"], cfg["seed"]
    )
    return campaigns.lock_to_earliest(tl).assign(source_name="OpenPhish")


def _evaluate(model: models.TrainedModel, stream: pd.DataFrame, fpr: float) -> dict:
    ev = models.exclude_seen(stream, model)
    s = models.score(model, ev)
    y = ev["label"].to_numpy()
    return {
        "n_phish": int((y == 1).sum()),
        "n_benign": int((y == 0).sum()),
        "recall_fixed": metrics.recall_at_threshold(y, s, model.threshold),
        "fpr_fixed": float(np.mean(s[y == 0] > model.threshold)) if (y == 0).any() else np.nan,
        "recall_at_1fpr": metrics.recall_at_fpr(y, s, fpr),
    }


def markdown_table(df: pd.DataFrame, digits: int = 4) -> str:
    """Plain Markdown table (floats rounded), no extra dependency."""

    def cell(v: object) -> str:
        if isinstance(v, float | np.floating):
            return "" if np.isnan(v) else f"{v:.{digits}f}"
        return str(v)

    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *body]) + "\n"


def _mean_recall(model: models.TrainedModel, rows: pd.DataFrame) -> float:
    return metrics.recall_at_threshold(rows["label"], models.score(model, rows), model.threshold)


def run_skeleton(
    cfg: dict,
    feed_repo: str | Path,
    benign: pd.DataFrame,
    out_dir: str | Path,
    provenance: dict | None = None,
) -> pd.DataFrame:
    """Run every stage once; write weekly_table.csv/.md, emerging_patterns.csv, summary.json.

    `benign`: url, domain, crawl_id, crawl_midpoint, benign_group, bucket. `provenance` (from
    `benign.benign_provenance`) is written into the outputs. Returns the weekly table.
    """
    provenance = provenance or {"source": "unspecified", "status": "provisional"}
    cfg = skeleton_config(cfg)
    sk, seed = cfg["skeleton"], cfg["seed"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    phish = phishing_weeks(cfg, feed_repo, cfg["sources"]["openphish_file"])
    b = benign.assign(url=benign["url"].map(canonicalize), source_name="CommonCrawl")
    b = b.dropna(subset=["url"])

    con = duckdb.connect()
    warehouse.create_schema(con)
    warehouse.load_star_schema(con, phish, b, cfg)
    weeks = list(warehouse.week_keys(con)[: sk["weeks"]])
    tw, rw = sk["train_weeks"], sk["ref_weeks"]
    train_w, ref_w, mon_w = weeks[:tw], weeks[tw : tw + rw], weeks[tw + rw :]

    monitored = {w: streams.build_stream(con, w, MODE, cfg, seed, "monitored") for w in weeks}
    training = pd.concat(
        [streams.build_stream(con, w, MODE, cfg, seed, "training") for w in train_w]
    ).drop_duplicates("url_key")
    model = models.train(training, "logreg", cfg, seed)
    anchor = streams.drop_labels(pd.concat([monitored[w] for w in train_w]))
    ref = radar.Reference.fit(anchor, model, None, cfg)

    fpr = cfg["model"]["fpr"]
    rows = []
    for w in ref_w + mon_w:  # loop over weeks
        sig = radar.signals(ref, monitored[w], "whole", "anchor")
        rows.append({"week_key": w, **_evaluate(model, monitored[w], fpr), **sig})
    table = pd.DataFrame(rows).set_index("week_key")
    table.insert(0, "phase", ["reference"] * len(ref_w) + ["monitored"] * len(mon_w))

    d = cfg["detect"]
    null = detect.fit_null(table.loc[ref_w, list(SIGNALS)])
    z = pd.DataFrame([detect.zscores(r, null) for r in table[list(SIGNALS)].to_dict("records")])
    for s in SIGNALS:
        table[f"z_{s}"] = z[s].to_numpy()
        cs = detect.cusum_series(table.loc[mon_w, f"z_{s}"], d["cusum_k"], d["cusum_h_default"])
        table.loc[mon_w, f"cusum_{s}"] = cs["cusum"]
        table.loc[mon_w, f"alarm_{s}"] = cs["alarm"]

    e, pcfg = cfg["explain"], cfg["patterns"]
    bins = features.fit_bins(anchor)
    vocab = features.token_vocab(anchor["url"], pcfg["token_min_count"])
    now = streams.drop_labels(pd.concat([monitored[w] for w in mon_w[-e["window_weeks"] :]]))
    ep = patterns.emerging_patterns(
        features.transactions(anchor, bins, vocab),
        features.transactions(now, bins, vocab),
        e["min_support"],
        e["min_count"],
        e["min_growth"],
        pcfg["max_len"],
    )
    sig_ep = explain.significant_patterns(ep, e["fdr_q"])
    ep.assign(itemsets=ep["itemsets"].map(lambda s: " & ".join(sorted(s)))).to_csv(
        out_dir / "emerging_patterns.csv", index=False
    )

    a = cfg["action"]
    label_w = mon_w[len(mon_w) // 2 - 1]
    after = [w for w in mon_w if w > label_w][: a["eval_weeks"]]
    cand = monitored[label_w]
    pick = policy.select(
        cand, "random", a["main"]["budget"], a["random_share"], model, ref, None, seed
    )
    labeled = policy.simulate_labels(cand.loc[pick], 0.0, seed)
    labeled = labeled.assign(label=labeled["label_observed"]).drop(columns="label_observed")
    m_policy = models.train(
        pd.concat([training, labeled]).drop_duplicates("url_key"), "logreg", cfg, seed
    )
    m_oracle = models.train(
        pd.concat([training, cand]).drop_duplicates("url_key"), "logreg", cfg, seed
    )
    eval_rows = models.exclude_seen(pd.concat([monitored[w] for w in after]), m_oracle)
    r = {
        k: _mean_recall(m, eval_rows)
        for k, m in (("none", model), ("policy", m_policy), ("oracle", m_oracle))
    }
    recovered = policy.recall_recovered(r["policy"], r["none"], r["oracle"], a["min_recovery_gap"])

    table.reset_index().to_csv(out_dir / "weekly_table.csv", index=False)
    shown = table.loc[mon_w].reset_index().drop(columns="phase")
    note = (
        f"Benign data: **{provenance['status']}** (source `{provenance['source']}`"
        + (
            f", {provenance['n_crawls']} of {provenance['n_crawls_window']} crawls"
            if "n_crawls" in provenance
            else ""
        )
        + "). Provisional numbers are not findings.\n\n"
    )
    (out_dir / "weekly_table.md").write_text(note + markdown_table(shown))
    summary = {
        "benign_provenance": provenance,
        "weeks": [int(w) for w in weeks],
        "phishing_urls": int(len(phish)),
        "benign_urls_loaded": int(
            con.execute("SELECT count(*) FROM fact_url_observation WHERE label = 0").fetchone()[0]
        ),
        "training_rows": int(len(training)),
        "training_phishing": int(training["label"].sum()),
        "threshold": model.threshold,
        "r_val": model.r_val,
        "alarms": {s: int(table[f"alarm_{s}"].fillna(False).astype(bool).sum()) for s in SIGNALS},
        "emerging_patterns": int(len(ep)),
        "significant_patterns": int(len(sig_ep)),
        "budget_retrain": {
            "label_week": int(label_w),
            "eval_weeks": [int(w) for w in after],
            "labels": int(len(labeled)),
            "phishing_labeled": int(labeled["label"].sum()),
            "recall": r,
            "recall_recovered": recovered,
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    log.info("skeleton: %s", {k: summary[k] for k in ("alarms", "significant_patterns")})
    return table
