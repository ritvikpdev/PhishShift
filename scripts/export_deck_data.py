"""Chart data and key numbers for the PowerPoint deck: docs/presentation/build/deck_data.json.

    python -m scripts.export_deck_data          # or: make deck-pptx (also builds the .pptx)

Counts, shares and rates only, never a URL. Reads the DuckDB warehouse (step 5),
data/processed/results/ and the step reports.
"""

import json

import duckdb
import numpy as np
import pandas as pd

from src.config import load_config, repo_path
from src.log import get_logger

log = get_logger("deck_data")
PLATFORMS = ["github.io", "vercel.app", "pages.dev", "r2.dev"]  # free hosting platforms
NAMES = {f"baseline:{b}": b.upper() for b in ("b1", "b2", "b3", "s1", "s2", "s3")}


def quarter_ticks(dates: pd.Series) -> list[str]:
    """Axis labels: the first week of each quarter, blank otherwise."""
    return [d.strftime("%b %Y") if d.day <= 7 and d.month in (1, 4, 7, 10) else "" for d in dates]


def main() -> None:
    cfg = load_config()
    res = repo_path(cfg["paths"]["results"])
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    out = {}

    q = con.execute(
        """select w.quarter, d.registered_domain as host, count(*) as n
        from fact_url_observation f join dim_domain d using (domain_key)
        join dim_week w using (week_key) where f.label = 1 group by all"""
    ).df()
    weeks = con.execute("select quarter, count(*) n from dim_week group by 1").df()
    q = q[q["quarter"].isin(set(weeks.loc[weeks["n"] >= 12, "quarter"]))]  # full quarters only
    tot = q.groupby("quarter")["n"].sum().sort_index()
    out["hosting"] = {
        "labels": [f"{x[:4]} {x[4:]}" for x in tot.index],
        "series": {
            h: (
                q[q["host"] == h].groupby("quarter")["n"].sum().reindex(tot.index, fill_value=0)
                / tot
                * 100
            )
            .round(1)
            .tolist()
            for h in PLATFORMS
        },
    }
    wk = con.execute(
        """select w.week_start, count(*) n from fact_url_observation f
        join dim_week w using (week_key) where f.label = 1 group by all order by 1"""
    ).df()
    con.close()
    out["weekly_phish"] = {
        "labels": quarter_ticks(pd.to_datetime(wk["week_start"])),
        "values": wk["n"].astype(int).tolist(),
    }

    ws = json.loads((repo_path("reports") / "warehouse_streams.json").read_text())
    keys = [
        ("https", "uses https"),
        ("has_subdomain", "has a subdomain"),
        ("has_query", "has a query string"),
        ("trailing_slash", "ends with /"),
    ]
    fr = ws["form_rates"]  # {"0": benign, "1": phishing}
    out["traits"] = {
        "labels": [label for _, label in keys],
        "benign": [round(fr["0"][k] * 100) for k, _ in keys],
        "phishing": [round(fr["1"][k] * 100) for k, _ in keys],
        "audit_auc": ws["audit_auc"],
    }

    w = pd.read_parquet(res / "weekly_metrics.parquet")
    w = w[(w["mode"] == "realistic") & (w["model"] == "logreg")].sort_values("week_key")
    labels = quarter_ticks(pd.to_datetime(w["week_key"].astype(str) + "1", format="%G%V%u"))
    recall4 = (w["recall_fixed"].rolling(4, min_periods=1).mean() * 100).round(1).tolist()
    dec = json.loads((repo_path("reports") / "decay.json").read_text())["h1"]
    fields = ("r_val", "recall_last", "value", "ci_lo", "ci_hi", "supported")
    out["decay"] = {
        "labels": labels,
        "recall4": recall4,
        "r_val": dec["realistic logreg"]["r_val"],
        "h1": {k: {f: dec[k][f] for f in fields} for k in dec},
    }

    inj = pd.read_parquet(res / "injection_results.parquet")
    h2 = json.loads((res / "hypothesis_h2.json").read_text())
    # Not computable = no finite step 9 threshold (constant signal on the null runs).
    th = pd.read_parquet(res / "thresholds.parquet").set_index("detector")["threshold"]
    dets = ["LF", *NAMES]
    excluded = [d for d in dets if d in th.index and not np.isfinite(th[d])]
    m = (
        inj[inj["detector"].isin(dets) & ~inj["detector"].isin(excluded)]
        .groupby("detector")["censored_delay"]
        .mean()
        .sort_values()
    )
    out["h2"] = {
        "labels": ["Label-free (LF)" if k == "LF" else NAMES[k] for k in m.index],
        "values": m.round(1).tolist(),
        "keys": list(m.index),
        "excluded": [NAMES[d] for d in excluded],
        "supported": h2["h2_supported"],
    }

    best = next(k for k in m.index if k != "LF")
    al = pd.read_parquet(res / "real_drift_alarms.parquet").set_index("week_key")
    lf = al["LF"].reindex(w["week_key"].to_numpy(), fill_value=False)
    bb = al[best].reindex(w["week_key"].to_numpy(), fill_value=False)
    out["real"] = {
        "labels": labels,
        "recall4": recall4,
        "lf": [8 if x else 0 for x in lf],
        "best": [4 if x else 0 for x in bb],
        "best_name": NAMES[best],
        "n_weeks": len(al),
        "counts": {NAMES.get(k, k): int(v) for k, v in al.sum().items()},
    }
    path = repo_path("docs/presentation/build/deck_data.json")
    path.write_text(json.dumps(out, indent=1) + "\n")
    log.info(
        "wrote %s: H1 %.3f; H2 %s (excluded %s); real alarms %s",
        path,
        dec["realistic logreg"]["value"],
        dict(zip(out["h2"]["labels"], out["h2"]["values"], strict=True)),
        out["h2"]["excluded"],
        out["real"]["counts"],
    )


if __name__ == "__main__":
    main()
