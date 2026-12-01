"""Results freeze and demo bundle (design step 16).

Draws the remaining report figures from the result files, writes reports/figures/manifest.json
(every figure with the sha256 of the files it was made from, the benign provenance and the
commit), and writes the offline demo bundle reports/demo/ (small CSV/JSON tables and figure copies,
no URLs) with its own manifest. The Streamlit app (app/streamlit_app.py) reads reports/demo/ only.
Figures and the bundle are marked provisional until the benign source is the complete panel.
"""

import json
import shutil

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src import benign, detect, freeze  # noqa: E402
from src.config import REPO_ROOT, load_config, repo_path  # noqa: E402
from src.log import get_logger  # noqa: E402
from src.runtime import track  # noqa: E402

log = get_logger("run_16")
MODE, KIND = "realistic", "logreg"
# Reference categorical palette (light mode), fixed per entity across every figure and the demo.
LF_BLUE, BEST_ORANGE, OTHER_GRAY = "#257de0", "#f47230", "#9c9c9c"
POLICY_COLORS = {
    "static": "#257de0",
    "weekly": "#f47230",
    "every_4_weeks": "#00b894",
    "alarm": "#6a4ce2",
}
TEXT, GRID = "#191919", "#e5e5e5"


def style(ax) -> None:
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#b3b3b3")
    ax.tick_params(colors="#666666")


def title(fig, text: str, status: str) -> None:
    if status != "final":
        text += f"\n{status.upper()}: benign data incomplete, not a finding"
    fig.suptitle(text, color=TEXT, fontsize=11)


def week_dates(keys: pd.Series) -> pd.Series:
    k = keys.astype(int)
    return pd.to_datetime(
        (k // 100).astype(str) + "-W" + (k % 100).astype(str).str.zfill(2) + "-1",
        format="%G-W%V-%u",
    )


def timeline(cfg: dict, res) -> pd.DataFrame:
    """Chronological realistic logreg: weekly recall (with CI) and the LF CUSUM with its step 9
    threshold; per-policy weekly recall alongside."""
    lay, d = cfg["layout"], cfg["detect"]
    sig = pd.read_parquet(res / "radar_signals.parquet")
    sig = sig[(sig["background"] == "chronological") & (sig["mode"] == MODE)].rename(
        columns={"week": "week_key"}
    )
    weeks = sorted(sig["week_key"].unique())
    z = detect.z_table(sig.drop(columns=["phase"]), weeks[: lay["ref_weeks"]], "week_key")
    z = z.loc[weeks[lay["ref_weeks"] :]]
    th = pd.read_parquet(res / "thresholds.parquet").set_index("detector")["threshold"]
    lf = detect.cusum_series(detect.detector_series(z, "LF"), d["cusum_k"], th["LF"])
    wm = pd.read_parquet(res / "weekly_metrics.parquet")
    wm = wm[(wm["mode"] == MODE) & (wm["model"] == KIND)].set_index("week_key")
    out = wm[["recall_fixed", "ci_lo", "ci_hi", "fpr_fixed", "n_phish", "n_benign"]].copy()
    out["lf_cusum"] = lf["cusum"].reindex(out.index)
    out["lf_alarm"] = lf["alarm"].reindex(out.index).astype("boolean")
    out["lf_threshold"] = float(th["LF"])
    pol = pd.read_parquet(res / "policy_results.parquet")
    wide = pol.pivot_table(index="week_key", columns="policy", values="recall_fixed")
    out = out.join(wide.add_prefix("policy_recall_"))
    out = out.reset_index()
    out.insert(1, "week_start", week_dates(out["week_key"]).dt.date.astype(str))
    return out


def fig_timeline(tl: pd.DataFrame, path, status: str) -> None:
    x = pd.to_datetime(tl["week_start"])
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, height_ratios=[3, 2])
    a.fill_between(x, tl["ci_lo"], tl["ci_hi"], color=LF_BLUE, alpha=0.15, lw=0)
    a.plot(x, tl["recall_fixed"], color=LF_BLUE, lw=2)
    a.set_ylim(0, 1.02)
    a.set_ylabel("recall at the fixed threshold", color=TEXT)
    style(a)
    b.plot(x, tl["lf_cusum"], color=LF_BLUE, lw=2)
    b.axhline(tl["lf_threshold"].iloc[0], color="#666666", lw=1, ls="--")
    b.annotate(
        "threshold (1 false alarm / 26 weeks)",
        (x.iloc[-1], tl["lf_threshold"].iloc[0]),
        xytext=(0, 4),
        ha="right",
        textcoords="offset points",
        color="#666666",
        fontsize=8,
    )
    al = tl["lf_alarm"].fillna(False).astype(bool)
    b.scatter(x[al], tl.loc[al, "lf_cusum"], s=36, color=LF_BLUE, edgecolor="white", lw=2, zorder=3)
    b.set_ylabel("LF CUSUM", color=TEXT)
    style(b)
    title(fig, "Real timeline: recall of the model trained once, and LF's alarms (dots)", status)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def h2_table(res) -> pd.DataFrame:
    h2 = json.loads((res / "hypothesis_h2.json").read_text())
    core = pd.DataFrame(h2["h2"]).assign(grid="core (stationary realistic logreg)")
    rows = [core.rename(columns={"baseline": "versus"})]
    conf = res / "hypothesis_h2_confirm.json"
    if conf.exists():
        c = pd.DataFrame(json.loads(conf.read_text())["confirm"])
        rows.append(c.rename(columns={"baseline": "versus", "run": "grid"}))
    cols = ["grid", "versus", "mean", "ci_lo", "ci_hi", "n_pairs", "lf_better"]
    return pd.concat(rows, ignore_index=True)[cols]


def short_run(name: str) -> str:
    """'stationary realistic hgb 10%' -> 'stationary, realistic, HGB, 10%'."""
    return ", ".join(w.upper() if w in ("hgb",) else w for w in name.split())


def fig_delays(h2: pd.DataFrame, best: str, path, status: str) -> None:
    core = h2[h2["grid"].str.startswith("core")]
    conf = h2[~h2["grid"].str.startswith("core")]
    fig, axes = plt.subplots(
        2, 1, figsize=(9, 5.6), sharex=True, height_ratios=[len(core), max(len(conf), 1)]
    )
    panels = (
        (axes[0], core, [v.replace("baseline:", "").upper() for v in core["versus"]]),
        (axes[1], conf, [short_run(g) for g in conf["grid"]]),
    )
    for ax, df, labels in panels:
        y = list(range(len(df)))
        colors = [BEST_ORANGE if v == best else OTHER_GRAY for v in df["versus"]]
        ax.hlines(y, df["ci_lo"], df["ci_hi"], color=colors, lw=2)
        ax.scatter(df["mean"], y, s=40, color=colors, edgecolor="white", lw=2, zorder=3)
        ax.axvline(0, color="#666666", lw=1)
        ax.set_yticks(y, labels, color=TEXT)
        ax.set_ylim(len(df) - 0.5, -0.5)
        style(ax)
    b = best.replace("baseline:", "").upper()
    axes[0].set_title(
        "Core grid (stationary, realistic, logreg): LF vs each baseline",
        color=TEXT,
        fontsize=10,
        loc="left",
    )
    axes[1].set_title(
        f"Confirm runs: LF vs {b} (best core baseline, orange)", color=TEXT, fontsize=10, loc="left"
    )
    axes[1].set_xlabel(
        "baseline minus LF censored delay, weeks (> 0: LF alarms sooner)", color=TEXT
    )
    title(
        fig,
        "H2: how much sooner LF alarms than each baseline (95% CI, matched false alarms)",
        status,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def spread(values: dict[str, float], gap: float) -> dict[str, float]:
    """Label positions for line ends: same order as the values, at least `gap` apart."""
    order = sorted(values, key=values.get)
    pos, last = {}, -float("inf")
    for k in order:
        pos[k] = max(values[k], last + gap)
        last = pos[k]
    return pos


def fig_policies(tl: pd.DataFrame, path, status: str) -> None:
    x = pd.to_datetime(tl["week_start"])
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ends = {}
    for name, color in POLICY_COLORS.items():
        col = f"policy_recall_{name}"
        if col in tl:
            ax.plot(x, tl[col], color=color, lw=2, label=name.replace("_", " "))
            last = tl[col].last_valid_index()
            if last is not None:
                ends[name] = (x[last], float(tl.loc[last, col]))
    for name, yl in spread({k: v[1] for k, v in ends.items()}, 0.045).items():
        ax.annotate(
            name.replace("_", " "),
            (ends[name][0], yl),
            xytext=(6, 0),
            textcoords="offset points",
            color=TEXT,
            fontsize=8,
            va="center",
        )
    ax.set_xlim(right=x.max() + pd.Timedelta(days=45))
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("recall at the model's own threshold", color=TEXT)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    style(ax)
    title(fig, "Retraining schedules on the real timeline (step 13)", status)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def demo_tables(cfg: dict, res, tl: pd.DataFrame, h2: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Small tables for the demo: no URLs, only aggregates and pattern items."""
    inj = pd.read_parquet(res / "injection_results.parquet")
    main = inj[~inj["detector"].str.startswith("lf:")]
    power = (
        main.groupby(["detector", "injection_type", "rate"])
        .agg(
            power=("detected", "mean"),
            censored_delay=("censored_delay", "mean"),
            runs=("detected", "size"),
        )
        .reset_index()
    )
    themes = pd.read_parquet(res / "themes.parquet")[
        [
            "family_id",
            "rate",
            "seed",
            "lf_alarm",
            "alarm_week",
            "themes",
            "best_theme_items",
            "best_theme_precision",
            "recovered",
            "signature",
        ]
    ]
    hyp = pd.read_parquet(res / "hypothesis_report.parquet")
    pol = pd.DataFrame(json.loads((repo_path("reports") / "action.json").read_text())["policies"])
    min_pairs = cfg["demo"]["min_pairs"]
    tables = {
        "headline": freeze.headline(hyp, min_pairs),
        "hypotheses": freeze.readable_hypotheses(hyp, min_pairs),
        "glossary": pd.DataFrame(list(freeze.GLOSSARY.items()), columns=["term", "meaning"]),
        "timeline": tl,
        "h2": h2.assign(versus=h2["versus"].map(freeze.plain)),
        "power": power.assign(detector=power["detector"].map(freeze.plain)),
        "themes": freeze.theme_outcomes(themes, cfg["explain"]["min_theme_precision"]),
        "policies": freeze.reliable_rates(pol, 1 / cfg["model"]["fpr"]),
    }
    real = res / "real_alarm_themes.parquet"
    if real.exists():
        tables["real_alarm_themes"] = pd.read_parquet(real).drop(
            columns="benign_status", errors="ignore"
        )
    return tables


def lead_summary(res) -> dict:
    """Best lag per detector of the real-drift lead-time test (step 9)."""
    lead = pd.read_parquet(res / "lead_time.parquet").dropna(subset=["rho"])
    best = lead.loc[lead.groupby("signal")["rho"].idxmax()]
    return {
        freeze.plain(r.signal): {"lag": int(r.lag), "rho": float(r.rho), "p": float(r.p_perm)}
        for r in best.itertuples()
    }


def main() -> None:
    cfg = load_config()
    res = repo_path(cfg["paths"]["results"])
    figs = repo_path(cfg["paths"]["figures"])
    demo = repo_path(cfg["paths"]["demo"])
    with track("16_freeze", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        status = prov["status"]
        commit = freeze.git_commit(REPO_ROOT)
        figs.mkdir(parents=True, exist_ok=True)
        best = json.loads((res / "hypothesis_h3.json").read_text())["best_baseline"]
        tl = timeline(cfg, res)
        h2 = h2_table(res)
        fig_timeline(tl, figs / "real_drift_timeline.png", status)
        fig_delays(h2, best, figs / "h2_delays.png", status)
        fig_policies(tl, figs / "policies.png", status)
        made_by = {
            "decay_curve.png": ["weekly_metrics.parquet"],
            "power_by_rate.png": ["injection_results.parquet"],
            "real_drift_timeline.png": [
                "radar_signals.parquet",
                "thresholds.parquet",
                "weekly_metrics.parquet",
            ],
            "h2_delays.png": ["hypothesis_h2.json", "hypothesis_h2_confirm.json"],
            "policies.png": ["policy_results.parquet"],
        }
        outputs = {
            figs / f: [res / i for i in ins if (res / i).exists()]
            for f, ins in made_by.items()
            if (figs / f).exists()
        }
        freeze.write_manifest(
            freeze.manifest(outputs, REPO_ROOT, prov, commit), figs / "manifest.json"
        )
        # demo bundle: tables + figure copies, its own manifest; the app reads only this folder
        if demo.exists():
            shutil.rmtree(demo)
        (demo / "figures").mkdir(parents=True)
        tables = demo_tables(cfg, res, tl, h2)
        bundle = {}
        for name, df in tables.items():
            p = demo / f"{name}.csv"
            df.to_csv(p, index=False)
            src = {
                "hypotheses": "hypothesis_report",
                "headline": "hypothesis_report",
                "real_alarm_themes": "real_alarm_themes",
            }.get(name)
            bundle[p] = [res / f"{src}.parquet"] if src else []
        for f in outputs:
            shutil.copy2(f, demo / "figures" / f.name)
            bundle[demo / "figures" / f.name] = [f]
        meta = {
            "provenance": prov,
            "commit": commit,
            "best_baseline": best,
            "lf_threshold": float(tl["lf_threshold"].iloc[0]),
            "cap_per_26_weeks": cfg["detect"]["max_false_alarms_per_26w"],
            "ratio": f"1:{cfg['modes'][MODE]['benign_ratio']}",
            "best_baseline_short": freeze.plain(best),
            "fpr_target": cfg["model"]["fpr"],
            "fpr_median_unseen": float(tl["fpr_fixed"].median()),
            "train_weeks": cfg["layout"]["train_weeks"],
            "ref_weeks": cfg["layout"]["ref_weeks"],
            "first_cusum_week": str(tl.loc[tl["lf_cusum"].first_valid_index(), "week_start"]),
            "lead_time": lead_summary(res),
        }
        (demo / "meta.json").write_text(json.dumps(meta, indent=2, default=str) + "\n")
        bundle[demo / "meta.json"] = []
        freeze.write_manifest(
            freeze.manifest(bundle, REPO_ROOT, prov, commit), demo / "manifest.json"
        )
        size = sum(p.stat().st_size for p in demo.rglob("*") if p.is_file())
        log.info("demo bundle: %d files, %.1f KB; status %s", len(bundle) + 1, size / 1024, status)


if __name__ == "__main__":
    main()
