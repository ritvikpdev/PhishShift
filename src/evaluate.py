"""Injection-grid statistics and the hypothesis report (design 0, 4.8)."""

import numpy as np
import pandas as pd


def censored_delay(results: pd.DataFrame, horizons: dict) -> pd.Series:
    """Delay if detected within the type's horizon, else horizon + 1."""
    h = results["injection_type"].map(lambda t: horizons[t]["horizon"])
    return results["delay_weeks"].where(results["detected"], h + 1).astype(float)


def paired_diff(
    results: pd.DataFrame,
    value: str,
    by: str,
    a: str,
    b: str,
    key: list[str],
    cluster: str,
    n_boot: int,
    seed: int,
) -> dict:
    """Mean of `value` (b - a), rows with `by` == a vs `by` == b paired on `key`, with a cluster
    bootstrap (resampling `cluster` values) 95% CI and a two-sided bootstrap p-value."""
    va = results[results[by] == a].set_index(key)[value]
    vb = results[results[by] == b].set_index(key)[value]
    diff = (vb - va).dropna().rename("diff").reset_index()
    if diff.empty:
        nan = float("nan")
        return {"mean": nan, "ci_lo": nan, "ci_hi": nan, "p": nan, "n_pairs": 0}
    groups = diff.groupby(cluster)["diff"]
    sums, counts = groups.sum().to_numpy(), groups.size().to_numpy()
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for i in range(n_boot):  # loop over bootstrap draws (clusters with replacement)
        pick = rng.integers(0, len(sums), len(sums))
        boots[i] = sums[pick].sum() / counts[pick].sum()
    lo, hi = np.percentile(boots, [2.5, 97.5])
    p = float(min(1.0, 2 * min((boots <= 0).mean(), (boots >= 0).mean())))
    return {
        "mean": float(diff["diff"].mean()),
        "ci_lo": float(lo),
        "ci_hi": float(hi),
        "p": max(p, 1 / n_boot),
        "n_pairs": int(len(diff)),
    }


def paired_delay_diff(
    results: pd.DataFrame, detector_a: str, detector_b: str, cluster: str, n_boot: int, seed: int
) -> dict:
    """Mean of censored delay (b - a) paired by (family, type, rate, seed), with a cluster
    bootstrap (resampling `cluster` values) 95% CI and a two-sided bootstrap p-value."""
    key = ["family_id", "injection_type", "rate", "seed"]
    return paired_diff(
        results, "censored_delay", "detector", detector_a, detector_b, key, cluster, n_boot, seed
    )


def holm(pvalues: pd.Series) -> pd.Series:
    """Holm-adjusted p-values (monotone, capped at 1)."""
    p = pvalues.sort_values()
    m = len(p)
    adj = (p * np.arange(m, 0, -1)).cummax().clip(upper=1.0)
    return adj.reindex(pvalues.index)


def _status(f: dict) -> str:
    p = f.get("provenance", {})
    return p.get("status", f.get("benign_status", "unknown"))


def h2_verdict(table: pd.DataFrame, thresholds: dict[str, float]) -> tuple[pd.DataFrame, bool]:
    """Add `computable` (the baseline has a finite null threshold) to the per-baseline H2 table;
    H2 holds when LF beats every computable baseline. A baseline whose signal is constant on the
    null never alarms, so beating it says nothing: it is listed but excluded from the verdict."""
    out = table.assign(
        computable=[bool(np.isfinite(thresholds.get(b, np.nan))) for b in table["baseline"]]
    )
    ok = out.loc[out["computable"], "lf_better"]
    return out, bool(len(ok)) and bool(ok.all())


def hypothesis_report(results_dir) -> pd.DataFrame:
    """H1-H4 rows from the hypothesis files present in `results_dir` (statistic, CI, supported).

    Reads hypothesis_h1 (step 6), hypothesis_h2 (10), hypothesis_h3 (11), hypothesis_h4_themes (12),
    hypothesis_h4_budget (13) and, when present, the step 14 files hypothesis_h1_replication,
    hypothesis_h1_sensitivity and hypothesis_h2_confirm. Columns: hypothesis, statistic, value,
    ci_lo, ci_hi, supported, notes (notes carry the benign status: provisional rows are not
    findings).
    """
    import json
    from pathlib import Path

    d = Path(results_dir)

    def load(name: str) -> dict | None:
        f = d / f"{name}.json"
        return json.loads(f.read_text()) if f.exists() else None

    nan = float("nan")
    rows = []

    def add(h, stat, value, lo, hi, ok, note, f):
        rows.append(
            {
                "hypothesis": h,
                "statistic": stat,
                "value": float(value) if value is not None else nan,
                "ci_lo": float(lo) if lo is not None else nan,
                "ci_hi": float(hi) if hi is not None else nan,
                "supported": bool(ok),
                "notes": f"{_status(f)}; {note}" if note else _status(f),
            }
        )

    if f := load("hypothesis_h1"):
        p = f["h1"][f["primary"]]
        add(
            "H1",
            "validation recall minus last-13-week recall",
            p["value"],
            p["ci_lo"],
            p["ci_hi"],
            p["supported"],
            f"primary run {f['primary']}",
            f,
        )
    if f := load("hypothesis_h1_replication"):
        p = f["h1"]
        add(
            "H1 (replication)",
            "same, Phishing.Database usable weeks",
            p["value"],
            p["ci_lo"],
            p["ci_hi"],
            p["supported"],
            f"{f['weeks']} usable weeks",
            f,
        )
    if f := load("hypothesis_h1_sensitivity"):
        for name, p in f["h1"].items():
            if "skipped" in p:
                add(
                    f"H1 (sensitivity: {name} benign)",
                    "same, static-set benign",
                    None,
                    None,
                    None,
                    False,
                    f"skipped: {p['skipped']}",
                    f,
                )
                continue
            add(
                f"H1 (sensitivity: {name} benign)",
                "same, static-set benign",
                p["value"],
                p["ci_lo"],
                p["ci_hi"],
                p["supported"],
                "",
                f,
            )
    if f := load("hypothesis_h2"):
        excluded = [r["baseline"] for r in f["h2"] if not r.get("computable", True)]
        for r in f["h2"]:
            ok = r.get("computable", True)
            add(
                "H2",
                f"{r['baseline']} minus LF censored delay (weeks)",
                r["mean"],
                r["ci_lo"],
                r["ci_hi"],
                r["lf_better"] and ok,
                f"Holm p {r['p_holm']:.3f}"
                + ("" if ok else "; not computable (constant on the null): excluded"),
                f,
            )
        add(
            "H2 (all baselines)",
            "LF faster than every computable baseline",
            None,
            None,
            None,
            f["h2_supported"],
            f"{f['runs']} injected runs"
            + (f"; excluded (constant on the null): {', '.join(excluded)}" if excluded else ""),
            f,
        )
    if f := load("hypothesis_h2_confirm"):
        for r in f["confirm"]:
            add(
                f"H2 (confirm: {r['run']})",
                f"{r['baseline']} minus LF censored delay (weeks)",
                r["mean"],
                r["ci_lo"],
                r["ci_hi"],
                r["lf_better"],
                f"{r['n_pairs']} pairs",
                f,
            )
    if f := load("hypothesis_h3"):
        r = f["fused_vs_lf_slow"]
        add(
            "H3",
            "LF minus FUSED censored delay on slow drift (weeks)",
            r["mean"],
            r["ci_lo"],
            r["ci_hi"],
            f["h3_supported"],
            "checks: "
            + "; ".join(
                f"{k.replace('_', ' ')}: {'yes' if v else 'no'}" for k, v in f["checks"].items()
            ),
            f,
        )
    if f := load("hypothesis_h4_themes"):
        add(
            "H4 (themes)",
            "share of step runs (rate >= 10%) whose family a theme recovers",
            f["recovery_all"],
            None,
            None,
            f["h4_themes_supported"],
            f"target {f['target']}; {f['runs']} runs",
            f,
        )
    if f := load("hypothesis_h4_budget"):
        for r in f["h4_budget"]:
            add(
                "H4 (budget)",
                f"{r['targeted']} minus {r['versus']} recall recovered",
                r["mean"],
                r["ci_lo"],
                r["ci_hi"],
                r["ci_lo"] > 0 if r["n_pairs"] else False,
                f"{r['n_pairs']} pairs",
                f,
            )
        add(
            "H4 (budget, overall)",
            "novelty or pattern beats random and uncertainty",
            None,
            None,
            None,
            f["h4_budget_supported"],
            f"recovery undefined in {sum(f['undefined'].values())} of {f['runs']} runs",
            f,
        )
    cols = ["hypothesis", "statistic", "value", "ci_lo", "ci_hi", "supported", "notes"]
    return pd.DataFrame(rows, columns=cols)
