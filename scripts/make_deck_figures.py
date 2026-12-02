"""Figures for the presentation deck (docs/presentation/figures/). Counts and rates only, no URLs.

    python -m scripts.make_deck_figures            # or: make deck-figures

Exploratory figures read the DuckDB warehouse (step 5); result figures read
data/processed/results/ and reports/decay.json. Rerun after the final run, then replace the
pictures in the deck (docs/presentation/README.md says how).
"""

import json
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src import benign  # noqa: E402
from src.config import load_config, repo_path  # noqa: E402
from src.log import get_logger  # noqa: E402

log = get_logger("deck_figures")
BG, INK, SOFT, GRID = "#F6F5F1", "#13233A", "#55606E", "#DEDBD3"
BLUE, ORANGE, AQUA, YELLOW, GREY = "#257DE0", "#F47230", "#00B894", "#F2A600", "#9C9C9C"
NAMES = {f"baseline:{b}": b.upper() for b in ("b1", "b2", "b3", "s1", "s2", "s3")}
#: Free hosting platforms shown in the hosting figure (platform names, not phishing hosts).
PLATFORMS = [("github.io", BLUE), ("vercel.app", ORANGE), ("pages.dev", AQUA), ("r2.dev", YELLOW)]


def style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 15,
            "axes.edgecolor": GRID,
            "axes.labelcolor": SOFT,
            "xtick.color": SOFT,
            "ytick.color": SOFT,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": BG,
            "axes.facecolor": BG,
        }
    )


def save(fig, out: Path, name: str) -> None:
    fig.tight_layout()
    fig.savefig(out / name, dpi=160)
    plt.close(fig)
    log.info("wrote %s", out / name)


def hosting_shift(con, out: Path) -> None:
    """Quarterly share of phishing URLs on four free hosting platforms (partial quarters out)."""
    df = con.execute(
        """select w.quarter, d.registered_domain as host, count(*) as n
        from fact_url_observation f join dim_domain d using (domain_key)
        join dim_week w using (week_key) where f.label = 1 group by all"""
    ).df()
    weeks = con.execute("select quarter, count(*) n from dim_week group by 1").df()
    full = set(weeks.loc[weeks["n"] >= 12, "quarter"])
    df = df[df["quarter"].isin(full)]
    tot = df.groupby("quarter")["n"].sum().sort_index()
    fig, ax = plt.subplots(figsize=(13, 5.8))
    x = range(len(tot))
    for host, color in PLATFORMS:
        s = df[df["host"] == host].groupby("quarter")["n"].sum().reindex(tot.index, fill_value=0)
        s = s / tot * 100
        ax.plot(x, s.to_numpy(), color=color, lw=2.5, marker="o", ms=8)
        ax.annotate(
            host,
            (len(tot) - 1, s.iloc[-1]),
            xytext=(10, 0),
            textcoords="offset points",
            va="center",
            color=INK,
        )
        log.info("%s share by quarter (%%): %s", host, s.round(1).to_dict())
    ax.set_xticks(list(x), [f"{q[:4]} {q[4:]}" for q in tot.index])
    ax.set_ylabel("share of phishing URLs (%)")
    ax.set_xlim(-0.3, len(tot) + 0.6)
    ax.grid(axis="y", color=GRID, lw=1)
    save(fig, out, "eda_hosting_shift.png")


def data_timeline(con, cfg: dict, out: Path) -> None:
    """Phishing URLs per week in the warehouse, with the planned benign crawl dates."""
    wk = con.execute(
        """select w.week_start, count(*) n from fact_url_observation f
        join dim_week w using (week_key) where f.label = 1 group by all order by 1"""
    ).df()
    crawls = benign.crawls_in_window(
        benign.load_collinfo(cfg), cfg["study"]["start"], cfg["study"]["end"]
    )
    urls = repo_path(cfg["paths"]["interim"]) / "benign" / "urls"
    have = {p.stem for p in urls.glob("*.parquet")}
    planned = [c for v in cfg["benign"]["fetch_parts"].values() for c in v]
    fig, ax = plt.subplots(figsize=(13, 5.6))
    ax.fill_between(wk["week_start"], wk["n"], color=ORANGE, alpha=0.25, lw=0)
    ax.plot(wk["week_start"], wk["n"], color=ORANGE, lw=2)
    for _, r in crawls[crawls["crawl_id"].isin(planned)].iterrows():
        done = r["crawl_id"] in have
        ax.axvline(r["midpoint"], color=BLUE if done else GREY, lw=2, ls="-" if done else "--")
    ax.set_ylabel("phishing URLs per week")
    ax.set_ylim(0, wk["n"].max() * 1.08)
    ax.grid(axis="y", color=GRID, lw=1)
    save(fig, out, "eda_data_timeline.png")
    log.info("crawls in hand: %d of %d planned", len(have & set(planned)), len(planned))


def traits(out: Path) -> None:
    """Simple URL traits by class, from the step 5 audit (reports/warehouse_streams.json)."""
    rep = json.loads((repo_path("reports") / "warehouse_streams.json").read_text())
    fr = rep["form_rates"]  # {"0": benign rates, "1": phishing rates}
    rates = pd.DataFrame({"benign": fr["0"], "phishing": fr["1"]}).T
    cols = {
        "https": "uses https",
        "has_subdomain": "has a subdomain",
        "has_query": "has a query string",
        "trailing_slash": "ends with /",
    }
    fig, ax = plt.subplots(figsize=(13, 5.6))
    for i, c in enumerate(cols):
        b, p = rates.loc["benign", c] * 100, rates.loc["phishing", c] * 100
        ax.barh(i + 0.2, b, height=0.36, color=GREY)
        ax.barh(i - 0.2, p, height=0.36, color=ORANGE)
        ax.text(b + 1, i + 0.2, f"{b:.0f}% benign", va="center", color=INK)
        ax.text(p + 1, i - 0.2, f"{p:.0f}% phishing", va="center", color=INK)
    ax.set_yticks(range(len(cols)), list(cols.values()))
    ax.invert_yaxis()
    ax.set_xlim(0, 125)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("share of URLs (%)")
    ax.grid(axis="x", color=GRID, lw=1)
    save(fig, out, "eda_traits.png")


def weekly(res: Path) -> tuple[pd.DataFrame, pd.Series]:
    w = pd.read_parquet(res / "weekly_metrics.parquet")
    w = w[(w["mode"] == "realistic") & (w["model"] == "logreg")].sort_values("week_key")
    return w, pd.to_datetime(w["week_key"].astype(str) + "1", format="%G%V%u")


def decay(res: Path, out: Path) -> None:
    """Weekly recall of the model trained once (realistic logreg) with its validation recall."""
    w, wk = weekly(res)
    dec = json.loads((repo_path("reports") / "decay.json").read_text())["h1"]["realistic logreg"]
    fig, ax = plt.subplots(figsize=(13, 5.8))
    ax.plot(wk, w["recall_fixed"] * 100, color=BLUE, alpha=0.25, lw=1.2)
    ax.plot(wk, w["recall_fixed"].rolling(4, min_periods=1).mean() * 100, color=BLUE, lw=3)
    ax.axhline(dec["r_val"] * 100, color=INK, lw=1.5, ls="--")
    ax.annotate(
        f"recall when trained: {dec['r_val']:.0%}",
        (wk.iloc[0], dec["r_val"] * 100),
        xytext=(0, 8),
        textcoords="offset points",
        color=INK,
    )
    ax.annotate(
        f"last 13 weeks: {dec['recall_last']:.0%}",
        (wk.iloc[-1], w["recall_fixed"].tail(4).mean() * 100),
        xytext=(-190, -40),
        textcoords="offset points",
        color=BLUE,
        fontweight="bold",
    )
    ax.set_ylim(0, 100)
    ax.set_ylabel("phishing caught (%)")
    ax.grid(axis="y", color=GRID, lw=1)
    save(fig, out, "deck_decay.png")
    log.info("H1: r_val %.3f, last %.3f", dec["r_val"], dec["recall_last"])


def h2_delay(res: Path, out: Path) -> str:
    """Mean censored delay per detector on the core grid; detectors with no threshold left out.
    Returns the fastest baseline."""
    inj = pd.read_parquet(res / "injection_results.parquet")
    th = json.loads((res / "hypothesis_h2.json").read_text()).get("thresholds", {})
    dets = ["LF", *NAMES]
    excluded = [d for d in dets if d in th and (th[d] is None or not np.isfinite(th[d]))]
    m = (
        inj[inj["detector"].isin(dets) & ~inj["detector"].isin(excluded)]
        .groupby("detector")["censored_delay"]
        .mean()
        .sort_values()
    )
    best = next(x for x in m.index if x != "LF")
    fig, ax = plt.subplots(figsize=(13, 5.8))
    colors = [BLUE if x == "LF" else ORANGE if x == best else GREY for x in m.index]
    ax.barh(range(len(m)), m.to_numpy(), color=colors, height=0.62)
    for i, v in enumerate(m.to_numpy()):
        ax.text(v + 0.08, i, f"{v:.1f} weeks", va="center", color=INK)
    ax.set_yticks(range(len(m)), ["Label-free (LF)" if k == "LF" else NAMES[k] for k in m.index])
    ax.invert_yaxis()
    ax.set_xlim(0, m.max() * 1.25)
    ax.set_xlabel("mean weeks from attack start to first alarm (missed = horizon + 1)")
    ax.grid(axis="x", color=GRID, lw=1)
    save(fig, out, "deck_h2_delay.png")
    log.info("H2 mean censored delay: %s; excluded: %s", m.round(2).to_dict(), excluded)
    return best


def real_timeline(res: Path, out: Path, best: str) -> None:
    """Recall (4-week mean) with the weeks LF and the fastest baseline alarmed on real data."""
    w, wk = weekly(res)
    al = pd.read_parquet(res / "real_drift_alarms.parquet").set_index("week_key")
    aw = pd.to_datetime(al.index.astype(str) + "1", format="%G%V%u")
    fig, ax = plt.subplots(figsize=(13, 5.8))
    ax.plot(wk, w["recall_fixed"].rolling(4, min_periods=1).mean() * 100, color=INK, lw=2.5)
    for det, color, y in (("LF", BLUE, 6), (best, ORANGE, 2)):
        hit = aw[al[det].to_numpy()]
        ax.scatter(hit, np.full(len(hit), y), color=color, s=40, marker="|", linewidths=3)
    ax.text(wk.iloc[0], 6, "LF alarms", color=BLUE, fontsize=14, va="center")
    ax.text(wk.iloc[0], 2, f"{NAMES[best]} alarms", color=ORANGE, fontsize=14, va="center")
    ax.set_ylim(0, 100)
    ax.set_ylabel("phishing caught (%), 4-week mean")
    ax.grid(axis="y", color=GRID, lw=1)
    save(fig, out, "deck_real_timeline.png")
    log.info("real-drift alarm weeks of %d: %s", len(al), al.sum().astype(int).to_dict())


def main() -> None:
    cfg = load_config()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else repo_path("docs/presentation/figures")
    out.mkdir(parents=True, exist_ok=True)
    style()
    res = repo_path(cfg["paths"]["results"])
    con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
    hosting_shift(con, out)
    data_timeline(con, cfg, out)
    con.close()
    traits(out)
    decay(res, out)
    best = h2_delay(res, out)
    real_timeline(res, out, best)


if __name__ == "__main__":
    main()
