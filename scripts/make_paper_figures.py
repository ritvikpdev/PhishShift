"""Figures for the final paper (reports/paper/figures/). Counts, rates and results only, no URLs.

    python -m scripts.make_paper_figures          # or: make paper-figures

Reads the final run's outputs and changes none of them: the DuckDB warehouse (exploratory figures),
data/processed/results/ and reports/*.json (result figures), reports/demo/timeline.csv (real-drift
timeline), reports/feedback/findings.json (brand features) and data/interim/phish/families.parquet
(family ids, read as fitted). Nothing is retrained or rescored; the clustering figures recompute
only a silhouette-by-k check and a 2-D SVD on seeded samples.
"""

import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.decomposition import TruncatedSVD  # noqa: E402

from src import families, inject  # noqa: E402
from src.config import load_config, repo_path  # noqa: E402
from src.log import get_logger  # noqa: E402
from src.runtime import track  # noqa: E402

log = get_logger("paper_figures")

INK, SOFT, GRID = "#1B2430", "#5B6573", "#E3E5E8"
LF, PHISH, BENIGN, BEST = "#1F5FBF", "#C8553D", "#8A93A0", "#E08A1E"
#: One colour per baseline, fixed across figures; LF is always the bold blue line.
BASE = {
    "baseline:b1": ("B1 uncertainty", "#E08A1E"),
    "baseline:b2": ("B2 score shift", "#7A9E3B"),
    "baseline:b3": ("B3 feature PSI", "#8E5BB5"),
    "baseline:s1": ("S1 n-gram JS", "#3FA7A0"),
    "baseline:s2": ("S2 orphan share", "#B0B6BE"),
    "baseline:s3": ("S3 novelty", "#C46A9A"),
}
#: Short names for the ten injected families, from their signature items (reports/explain.md).
FAMILY = {
    1: "1  pages.dev hosting",
    2: "2  .cfd / .club / .cyou",
    3: "3  /mobile/front paths",
    4: "4  .app (vercel) hosting",
    5: "5  github.io / ipfs",
    7: "7  azurewebsites login",
    9: "9  wixsite / file shares",
    10: "10 .top / .xin",
    11: "11 .py / .ml / .mu",
    12: "12 .icu / .top pay pages",
}
PLATFORMS = [("github.io", "#1F5FBF"), ("vercel.app", "#C8553D"), ("pages.dev", "#3FA7A0")]
SNAPSHOT_CHANGE = "2025-06-03"  # OpenPhish went from minute to 12-hour snapshots (design 2.2)


def style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.edgecolor": "#C9CDD2",
            "axes.labelcolor": INK,
            "xtick.color": SOFT,
            "ytick.color": SOFT,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "legend.frameon": False,
            "figure.facecolor": "white",
        }
    )


def save(fig, out: Path, name: str) -> None:
    fig.tight_layout()
    fig.savefig(out / name, dpi=200)
    plt.close(fig)
    log.info("wrote %s", out / name)


def week_dates(keys: pd.Series) -> pd.Series:
    return pd.to_datetime(keys.astype(str) + "1", format="%G%V%u")


# ----- exploratory data analysis (warehouse) ---------------------------------------------------


def eda_volume(con, out: Path) -> None:
    """Phishing URLs per week (in scope) and benign URLs per Common Crawl crawl."""
    wk = con.execute(
        """select w.week_start, count(*) n from fact_url_observation f
        join dim_week w using (week_key) where f.label = 1 group by all order by 1"""
    ).df()
    cr = con.execute(
        """select crawl_id, count(*) n from fact_url_observation where label = 0
        group by 1 order by 1"""
    ).df()
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 6.4), gridspec_kw={"height_ratios": [3, 2]})
    a.fill_between(wk["week_start"], wk["n"], color=PHISH, alpha=0.18, lw=0)
    a.plot(wk["week_start"], wk["n"], color=PHISH, lw=1.8)
    a.axhline(
        wk["n"].median(), color=SOFT, lw=1, ls="--", label=f"median {wk['n'].median():,.0f} a week"
    )
    a.legend(loc="upper right", fontsize=10)
    a.axvline(pd.Timestamp(SNAPSHOT_CHANGE), color=INK, lw=1, ls=":")
    a.text(
        pd.Timestamp(SNAPSHOT_CHANGE),
        wk["n"].max() * 0.97,
        "  feed moves to 12-hour snapshots",
        color=INK,
        va="top",
        fontsize=10,
    )
    a.set_title("A. Phishing URLs per week (OpenPhish, path-bearing URLs)")
    a.set_ylabel("URLs per week")
    a.set_ylim(0, wk["n"].max() * 1.08)
    b.bar(cr["crawl_id"].str.replace("CC-MAIN-", ""), cr["n"] / 1000, color=BENIGN, width=0.65)
    for i, v in enumerate(cr["n"] / 1000):
        b.text(i, v + 1.5, f"{v:.0f}k", ha="center", fontsize=9.5, color=INK)
    b.set_title("B. Benign URLs per Common Crawl crawl (fixed domain panel)")
    b.set_ylabel("URLs (thousands)")
    b.set_ylim(0, cr["n"].max() / 1000 * 1.2)
    b.grid(axis="x", visible=False)
    save(fig, out, "eda_volume.png")
    log.info("phishing %d over %d weeks; benign %d", wk["n"].sum(), len(wk), cr["n"].sum())


def eda_traits(con, out: Path) -> None:
    """How phishing and benign URLs differ: simple traits, length, and top-level domains."""
    rep = json.loads((repo_path("reports") / "warehouse_streams.json").read_text())
    fr = rep["form_rates"]
    lens = con.execute(
        """select f.label, u.url_length
        from fact_url_observation f join dim_url u using (url_key)"""
    ).df()
    tld = con.execute(
        """select f.label, d.tld, count(*) n from fact_url_observation f
        join dim_domain d using (domain_key) group by all"""
    ).df()
    tld["share"] = tld["n"] / tld.groupby("label")["n"].transform("sum") * 100
    top = tld[tld["label"] == 1].nlargest(10, "share")["tld"].tolist()
    piv = tld.pivot_table(index="tld", columns="label", values="share", fill_value=0).loc[top]

    fig = plt.figure(figsize=(10, 8.2))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.15])
    a, b, c = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, :])
    traits = {
        "https": "uses https",
        "has_subdomain": "has a subdomain",
        "has_query": "has a query string",
        "trailing_slash": "ends with /",
    }
    y = np.arange(len(traits))
    bv = [fr["0"][k] * 100 for k in traits]
    pv = [fr["1"][k] * 100 for k in traits]
    a.barh(y - 0.19, pv, height=0.36, color=PHISH, label="phishing")
    a.barh(y + 0.19, bv, height=0.36, color=BENIGN, label="benign")
    for i in range(len(traits)):
        a.text(pv[i] + 1.5, i - 0.19, f"{pv[i]:.0f}%", va="center", fontsize=9.5)
        a.text(bv[i] + 1.5, i + 0.19, f"{bv[i]:.0f}%", va="center", fontsize=9.5)
    a.set_yticks(y, list(traits.values()))
    a.invert_yaxis()
    a.set_xlim(0, 118)
    a.set_xlabel("share of URLs (%)")
    a.set_title("A. Simple URL traits")
    a.legend(loc="lower right", fontsize=9.5)
    a.grid(axis="y", visible=False)

    bins = np.arange(0, 301, 10)
    for lab, color, name in ((1, PHISH, "phishing"), (0, BENIGN, "benign")):
        v = lens.loc[lens["label"] == lab, "url_length"].clip(upper=300)
        b.hist(v, bins=bins, density=True, color=color, alpha=0.55, label=name)
        b.axvline(v.median(), color=color, lw=1.6, ls="--")
        log.info("%s median URL length %.0f", name, v.median())
    b.set_xlabel("URL length (characters, capped at 300)")
    b.set_ylabel("density")
    b.set_title("B. URL length (dashed: median)")
    b.legend(fontsize=9.5)

    x = np.arange(len(top))
    c.bar(x - 0.2, piv[1], width=0.4, color=PHISH, label="phishing")
    c.bar(x + 0.2, piv[0], width=0.4, color=BENIGN, label="benign")
    for i in range(len(top)):
        c.text(x[i] - 0.2, piv[1].iloc[i] + 0.6, f"{piv[1].iloc[i]:.0f}", ha="center", fontsize=9)
        c.text(x[i] + 0.2, piv[0].iloc[i] + 0.6, f"{piv[0].iloc[i]:.0f}", ha="center", fontsize=9)
    c.set_xticks(x, ["." + t for t in top])
    c.set_ylabel("share of URLs (%)")
    c.set_title("C. The 10 most common top-level domains in phishing, and their share in benign")
    c.legend(fontsize=9.5)
    c.grid(axis="x", visible=False)
    save(fig, out, "eda_traits.png")


def eda_drift(con, out: Path) -> None:
    """Phishing changes over time: hosting platforms and attack families by quarter."""
    q = con.execute("select quarter, count(*) n from dim_week group by 1").df()
    full = sorted(q.loc[q["n"] >= 12, "quarter"])
    host = con.execute(
        """select w.quarter, d.registered_domain host, count(*) n from fact_url_observation f
        join dim_domain d using (domain_key) join dim_week w using (week_key)
        where f.label = 1 group by all"""
    ).df()
    fam = con.execute(
        """select w.quarter, c.family_id, count(*) n from fact_url_observation f
        join dim_campaign c using (campaign_key) join dim_week w using (week_key)
        where f.label = 1 group by all"""
    ).df()
    host, fam = host[host["quarter"].isin(full)], fam[fam["quarter"].isin(full)]
    tot = host.groupby("quarter")["n"].sum().reindex(full)
    labels = [f"{s[:4]} {s[4:]}" for s in full]

    fig = plt.figure(figsize=(10, 9.4))
    gs = fig.add_gridspec(2, 1, height_ratios=[1, 1.45])
    a, b = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    x = np.arange(len(full))
    for name, color in PLATFORMS:
        s = host[host["host"] == name].groupby("quarter")["n"].sum().reindex(full, fill_value=0)
        s = s / tot * 100
        a.plot(x, s.to_numpy(), color=color, lw=2.2, marker="o", ms=5)
        a.annotate(
            name,
            (x[-1], s.iloc[-1]),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=color,
            fontweight="bold",
        )
        log.info("%s share by quarter: %s", name, s.round(1).to_dict())
    a.set_xticks(x, labels)
    a.set_xlim(-0.3, len(full) + 0.4)
    a.set_ylim(0, None)
    a.set_ylabel("share of phishing URLs (%)")
    a.set_title("A. Free hosting platforms rise and fall")

    fam["name"] = fam["family_id"].map(FAMILY).fillna("other families (0, 6, 8, 13, 14)")
    fam_tot = fam.groupby("quarter")["n"].sum()
    share = fam.groupby(["name", "quarter"])["n"].sum().unstack().reindex(columns=full)
    share = share.div(fam_tot.reindex(full), axis=1).fillna(0) * 100
    order = [*FAMILY.values(), "other families (0, 6, 8, 13, 14)"]
    share = share.reindex(order)
    grid = share.to_numpy().copy()
    grid[-1, :] = (
        np.nan
    )  # the catch-all row is printed, not coloured, so it does not swamp the scale
    cmap = matplotlib.colormaps["Blues"].copy()
    cmap.set_bad("#F4F5F7")
    im = b.imshow(np.ma.masked_invalid(grid), aspect="auto", cmap=cmap, vmin=0, vmax=25)
    for i in range(share.shape[0]):
        for j in range(share.shape[1]):
            v = share.iat[i, j]
            if i == len(order) - 1:
                text, color = f"{v:.0f}", INK
            else:
                text, color = (f"{v:.1f}" if v < 10 else f"{v:.0f}"), ("white" if v > 15 else INK)
            b.text(j, i, text, ha="center", va="center", fontsize=9, color=color)
    b.set_xticks(x, labels)
    b.set_yticks(range(len(order)), order)
    b.grid(False)
    b.set_title("B. Share of each quarter's phishing by attack family (%)")
    cb = fig.colorbar(im, ax=b, fraction=0.025, pad=0.01)
    cb.set_label("% of the quarter (scale capped at 25)")
    save(fig, out, "eda_drift.png")


# ----- results ----------------------------------------------------------------------------------


def power_by_rate(res: Path, out: Path) -> None:
    """Detection power by injection rate, core grid, matched false-alarm rate."""
    inj = pd.read_parquet(res / "injection_results.parquet")
    inj = inj[inj["detector"].isin(["LF", *BASE])]
    p = inj.groupby(["injection_type", "detector", "rate"])["detected"].mean().reset_index()
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.8), sharey=True)
    for ax, kind in zip(axes, ("step", "ramp"), strict=True):
        d = p[p["injection_type"] == kind]
        for det, (_name, color) in BASE.items():
            s = d[d["detector"] == det].sort_values("rate")
            ax.plot(s["rate"] * 100, s["detected"] * 100, color=color, lw=1.4, marker="o", ms=4)
        s = d[d["detector"] == "LF"].sort_values("rate")
        ax.plot(s["rate"] * 100, s["detected"] * 100, color=LF, lw=3, marker="o", ms=6)
        ax.annotate(
            "LF",
            (40, s["detected"].iloc[-1] * 100),
            xytext=(6, 0),
            textcoords="offset points",
            color=LF,
            fontweight="bold",
            va="center",
        )
        ax.set_xticks([5, 10, 20, 40])
        ax.set_xlabel("injected share of weekly phishing (%)")
        ax.set_title(f"{kind} injection")
        ax.set_ylim(-3, 100)
    axes[0].set_ylabel("runs detected within the horizon (%)")
    handles = [plt.Line2D([], [], color=LF, lw=3, label="LF (label-free)")] + [
        plt.Line2D([], [], color=c, lw=1.4, marker="o", ms=4, label=n) for n, c in BASE.values()
    ]
    fig.legend(
        handles=handles, loc="lower center", ncol=4, fontsize=9.5, bbox_to_anchor=(0.5, -0.01)
    )
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.savefig(out / "power_by_rate.png", dpi=200)
    plt.close(fig)
    log.info("wrote %s", out / "power_by_rate.png")


def real_timeline(out: Path) -> None:
    """Recall of the model trained once, and the LF CUSUM with its alarms, on the real stream."""
    tl = pd.read_csv(repo_path("reports") / "demo" / "timeline.csv", parse_dates=["week_start"])
    x = tl["week_start"]
    fig, (a, b) = plt.subplots(
        2, 1, figsize=(10.5, 6.6), sharex=True, gridspec_kw={"height_ratios": [1.2, 1]}
    )
    a.fill_between(x, tl["ci_lo"] * 100, tl["ci_hi"] * 100, color=LF, alpha=0.12, lw=0)
    a.plot(x, tl["recall_fixed"] * 100, color=LF, lw=1.8)
    a.set_ylim(0, 100)
    a.set_ylabel("recall at the fixed\nthreshold (%)")
    a.set_title("A. Weekly recall of the model trained once (band: 95% CI)")
    h = tl["lf_threshold"].iloc[0]
    b.plot(x, tl["lf_cusum"], color=SOFT, lw=1.4)
    al = tl["lf_alarm"].fillna(False).astype(bool)
    b.scatter(x[al], tl.loc[al, "lf_cusum"], color=LF, s=26, zorder=3, label="LF alarm")
    b.axhline(
        h,
        color=INK,
        lw=1,
        ls="--",
        label=f"alarm threshold h = {h:.2f} (calibrated: 1 false alarm per 26 weeks)",
    )
    b.set_ylabel("LF CUSUM")
    b.set_ylim(0, tl["lf_cusum"].max() * 1.35)
    b.set_title(f"B. LF detector statistic; {int(al.sum())} alarms on real drift")
    b.legend(loc="upper left", fontsize=9.5, ncol=2)
    save(fig, out, "real_timeline.png")


def policies(res: Path, out: Path) -> None:
    """Recall under four retraining schedules on the real stream (4-week mean)."""
    pol = pd.read_parquet(res / "policy_results.parquet")
    names = {
        "static": "never retrain",
        "weekly": "every week",
        "every_4_weeks": "every 4 weeks",
        "alarm": "at each LF alarm",
    }
    colors = {"static": BENIGN, "weekly": "#3FA7A0", "every_4_weeks": "#8E5BB5", "alarm": LF}
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    for p, name in names.items():
        d = pol[pol["policy"] == p].sort_values("week_key")
        x = week_dates(d["week_key"])
        y = d["recall_fixed"].rolling(4, min_periods=1).mean() * 100
        lw = 2.6 if p in ("static", "alarm") else 1.5
        label = f"{name}: mean {d['recall_fixed'].mean():.0%}, {int(d['retrains'].max())} retrains"
        ax.plot(x, y, color=colors[p], lw=lw, label=label)
    ax.set_ylim(0, 100)
    ax.set_ylabel("recall at the model's own\nthreshold (%), 4-week mean")
    ax.legend(loc="lower left", fontsize=9.5, ncol=2)
    save(fig, out, "policies.png")


def brand_prevalence(out: Path) -> None:
    """Share of URLs with each brand feature, phishing vs benign, for both brand lists."""
    f = json.loads((repo_path("reports") / "feedback" / "findings.json").read_text())
    lists = {"phished_brands": "37 commonly phished brands", "tranco_top100": "Tranco top 100"}
    feats = {
        "brand_outside": "brand outside the\nregistered domain",
        "brand_combo": "brand inside a\nlonger domain name",
        "brand_lookalike": "look-alike of\na brand",
    }
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), sharey=True)
    for ax, (key, title) in zip(axes, lists.items(), strict=True):
        d = pd.DataFrame(f["prevalence"][key]).set_index("feature").loc[list(feats)]
        y = np.arange(len(feats))
        ax.barh(y - 0.19, d["phishing"] * 100, height=0.36, color=PHISH, label="phishing")
        ax.barh(y + 0.19, d["benign"] * 100, height=0.36, color=BENIGN, label="benign")
        for i in range(len(feats)):
            ax.text(
                d["phishing"].iloc[i] * 100 + 0.3,
                i - 0.19,
                f"{d['phishing'].iloc[i]:.1%}",
                va="center",
                fontsize=9.5,
            )
            ax.text(
                d["benign"].iloc[i] * 100 + 0.3,
                i + 0.19,
                f"{d['benign'].iloc[i]:.1%}",
                va="center",
                fontsize=9.5,
            )
        ax.set_yticks(y, list(feats.values()))
        ax.set_xlim(0, 19)
        ax.set_xlabel("share of URLs (%)")
        ax.set_title(title)
        ax.grid(axis="y", visible=False)
    axes[0].invert_yaxis()  # shared y axis: inverting once flips both panels
    axes[1].legend(loc="lower right", fontsize=9.5)
    save(fig, out, "brand_prevalence.png")


# ----- clustering (attack families) -------------------------------------------------------------


def clusters_selection(cfg: dict, X, out: Path) -> None:  # noqa: N803
    """How k was chosen: the k picked per 4-week block, and silhouette by k on a seeded sample."""
    fam = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"]
    blocks = pd.DataFrame(fam["blocks"])
    fa, sample = cfg["families"], cfg["families"]["silhouette_sample"]
    rng = np.random.default_rng(cfg["seed"])
    idx = rng.choice(X.shape[0], size=min(4 * sample, X.shape[0]), replace=False)
    sil = families.fit_families(X[idx], fa["k_grid"], cfg["seed"], sample).silhouettes
    log.info("silhouette by k on %d sampled URLs: %s", len(idx), sil)

    fig, (a, b) = plt.subplots(
        1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [3, 2]}, sharey=False
    )
    a.plot(blocks["block"] + 1, blocks["silhouette"], color=LF, lw=1.8, marker="o", ms=4)
    a.set_title("A. Silhouette of the chosen k, per 4-week block")
    a.set_xlabel("4-week block (1 = first weeks of the feed)")
    a.set_ylabel("cosine silhouette")
    a.set_ylim(0, blocks["silhouette"].max() * 1.3)
    counts = blocks["k"].value_counts().sort_index()
    a.text(
        0.02,
        0.96,
        "k chosen: " + ", ".join(f"k={k} in {n}" for k, n in counts.items()),
        transform=a.transAxes,
        va="top",
        fontsize=9.5,
        color=INK,
    )
    ks = sorted(sil)
    colours = [LF if k == cfg["inject"]["global_k"] else BENIGN for k in ks]
    b.bar([str(k) for k in ks], [sil[k] for k in ks], color=colours, width=0.6)
    for i, k in enumerate(ks):
        b.text(i, sil[k] + 0.003, f"{sil[k]:.3f}", ha="center", fontsize=9.5, color=INK)
    b.set_title(f"B. Silhouette by k, {len(idx):,} phishing URLs")
    b.set_xlabel("k (number of families)")
    b.set_ylim(0, max(sil.values()) * 1.4)
    b.grid(axis="x", visible=False)
    b.text(
        0.02,
        0.96,
        f"global k={cfg['inject']['global_k']}: bootstrap ARI "
        f"{fam['ari_mean']:.2f} (sd {fam['ari_sd']:.2f})",
        transform=b.transAxes,
        va="top",
        fontsize=9.5,
        color=INK,
    )
    save(fig, out, "clusters_selection.png")


def clusters_map(cfg: dict, X, fam: pd.Series, out: Path) -> None:  # noqa: N803
    """The 15 global families: their sizes (which were eligible and picked), and a 2-D map."""
    inj = cfg["inject"]
    picked = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"][
        "picked"
    ]
    sizes = fam.value_counts().sort_values()
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5.6), gridspec_kw={"width_ratios": [2, 3]})
    cap = inj["max_family_share"] * len(fam)
    colours = [LF if f in picked else BENIGN for f in sizes.index]
    a.barh([f"family {f}" for f in sizes.index], sizes / 1000, color=colours, height=0.7)
    a.axvline(cap / 1000, color=PHISH, lw=1, ls="--", label=f"catch-all cap ({cap / 1000:.0f}k)")
    a.axvline(inj["min_family_size"] / 1000, color=SOFT, lw=1, ls=":", label="minimum size (1k)")
    for i, v in enumerate(sizes / 1000):
        a.text(v + 1, i, f"{v:.1f}k", va="center", fontsize=9, color=INK)
    a.set_xlabel("URLs (thousands)")
    a.set_xlim(0, sizes.max() / 1000 * 1.15)
    a.set_title("A. Family sizes (blue = injected)")
    a.legend(loc="center right", fontsize=9)
    a.grid(axis="y", visible=False)

    rng = np.random.default_rng(cfg["seed"])
    idx = np.sort(rng.choice(X.shape[0], size=min(8000, X.shape[0]), replace=False))
    xy = TruncatedSVD(n_components=2, random_state=cfg["seed"]).fit_transform(X[idx])
    f_s = fam.to_numpy()[idx]
    other = ~np.isin(f_s, picked)
    b.scatter(xy[other, 0], xy[other, 1], s=4, color="#D5D9DE", lw=0, label="not picked")
    palette = plt.get_cmap("tab10").colors
    order = sorted(picked, key=lambda f: -sizes[f])  # small families drawn last, on top
    for c, f in zip(palette, order, strict=False):
        m = f_s == f
        b.scatter(xy[m, 0], xy[m, 1], s=5, color=c, lw=0, alpha=0.8, label=FAMILY.get(f, str(f)))
    b.set_title(f"B. {len(idx):,} phishing URLs, first two SVD axes")
    b.set_xlabel("SVD component 1")
    b.set_ylabel("SVD component 2")
    h, lab = b.get_legend_handles_labels()
    keep = [0] + [1 + order.index(f) for f in picked]  # legend in family order
    h, lab = [h[i] for i in keep], [lab[i] for i in keep]
    b.legend(h, lab, loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize=8.5, markerscale=3)
    save(fig, out, "clusters_map.png")
    log.info("family map: %d sampled URLs, %d picked families", len(idx), len(picked))


def clustering(cfg: dict, out: Path) -> None:
    """Rebuild the family feature matrix from the final run's family file (same URLs, same IDF)
    and draw the two clustering figures. Family ids are read, never refitted."""
    fp = pd.read_parquet(repo_path(cfg["paths"]["interim"]) / "phish" / "families.parquet")
    X = inject.family_matrix(fp["url"], cfg["features"])  # noqa: N806
    clusters_selection(cfg, X, out)
    clusters_map(cfg, X, fp["family_id"], out)


# ----- display equations (the paper's three formulas, as images for the PDF) -------------------

#: (file, mathtext) for each display equation in the paper, in order of appearance.
EQUATIONS = [
    (
        "eq_lf_score.png",
        r"$Z_w \;=\; \max_{\mathrm{slice}\,\in\,\{\mathrm{risky},\,\mathrm{novel}\},\;"
        r"\mathrm{ref}\,\in\,\{\mathrm{anchor},\,\mathrm{recent}\}}\;"
        r"\dfrac{1}{5}\left(z_{S1}+z_{S2}+z_{S3}+z_{S4}+z_{D1}\right)$",
    ),
    (
        "eq_cusum.png",
        r"$C_w \;=\; \max\left(0,\; C_{w-1}+Z_w-k\right),\qquad k=0.5,"
        r"\qquad \mathrm{alarm\ when}\;\; C_w>h$",
    ),
    (
        "eq_recovered.png",
        r"$\mathrm{recall\ recovered} \;=\; \dfrac{R_{\mathrm{policy}}-R_{\mathrm{no\ retrain}}}"
        r"{R_{\mathrm{oracle}}-R_{\mathrm{no\ retrain}}}$",
    ),
]


def equations(out: Path) -> None:
    """Render each display equation with matplotlib mathtext, tightly cropped on white."""
    for name, tex in EQUATIONS:
        fig = plt.figure(figsize=(0.01, 0.01))
        fig.text(0, 0, tex, fontsize=15, color=INK)
        fig.savefig(out / name, dpi=200, bbox_inches="tight", pad_inches=0.06, facecolor="white")
        plt.close(fig)
        log.info("wrote %s", out / name)


def main() -> None:
    cfg = load_config()
    out = repo_path("reports/paper/figures")
    out.mkdir(parents=True, exist_ok=True)
    style()
    res = repo_path(cfg["paths"]["results"])
    with track("paper_figures", repo_path("reports/paper/runtime.csv")):
        con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
        eda_volume(con, out)
        eda_traits(con, out)
        eda_drift(con, out)
        con.close()
        power_by_rate(res, out)
        real_timeline(out)
        policies(res, out)
        brand_prevalence(out)
        clustering(cfg, out)
        equations(out)


if __name__ == "__main__":
    main()
