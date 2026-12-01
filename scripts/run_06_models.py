"""Features, models, calibration and the decay curve (design step 6, H1).

For each (mode, model): train on the first `layout.train_weeks` chronological weeks (training
view), score every later monitored week, and compute the H1 statistic over the last
`model.h1_last_weeks` weeks. Writes data/processed/results/weekly_metrics.parquet,
reports/decay.{md,json} and reports/figures/decay_curve.png; all carry the benign provenance.
"""

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src import benign, decay, models  # noqa: E402
from src.config import load_config, repo_path  # noqa: E402
from src.log import get_logger  # noqa: E402
from src.runtime import track  # noqa: E402
from src.skeleton import markdown_table  # noqa: E402

log = get_logger("run_06")
RUNS = [("realistic", "logreg"), ("realistic", "hgb"), ("dev", "logreg")]  # first = primary H1


def load_stream(cfg: dict, mode: str, view: str) -> pd.DataFrame:
    path = repo_path(cfg["paths"]["processed"]) / "streams" / "chronological" / mode / view
    df = pd.read_parquet(path)
    return df.assign(week_key=df["week_key"].astype("int64"))


def figure(weekly: pd.DataFrame, path, status: str) -> None:
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for (mode, kind), g in weekly.groupby(["mode", "model"], sort=False):
        x = pd.to_datetime(
            (g["week_key"] // 100).astype(str)
            + "-W"
            + (g["week_key"] % 100).astype(str).str.zfill(2)
            + "-1",
            format="%G-W%V-%u",
        )
        line = ax.plot(x, g["recall_fixed"], label=f"{mode} {kind}", lw=1.4)[0]
        if (mode, kind) == RUNS[0]:
            ax.fill_between(x, g["ci_lo"], g["ci_hi"], color=line.get_color(), alpha=0.18, lw=0)
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("recall at the fixed 1% FPR threshold")
    title = "Model trained once on the first 8 weeks, tested on every later week"
    if status != "final":
        title += f"\n{status.upper()}: benign data incomplete, not a finding"
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    """Train each (mode, model), measure weekly decay and the H1 statistic."""
    cfg = load_config()
    lay, m = cfg["layout"], cfg["model"]
    with track("06_models", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        weekly, h1 = [], {}
        for mode, kind in RUNS:
            train_df = load_stream(cfg, mode, "training")
            mon = load_stream(cfg, mode, "monitored")
            weeks = sorted(mon["week_key"].unique())
            model = models.train(train_df, kind, cfg, cfg["seed"])
            later = mon[mon["week_key"].isin(weeks[lay["train_weeks"] :])]
            w = decay.weekly_metrics(
                model, later, "week_key", m["fpr"], m["bootstrap_n"], cfg["seed"]
            )
            weekly.append(
                w.assign(mode=mode, model=kind, background="chronological", policy="static")
            )
            last = mon[mon["week_key"].isin(weeks[-m["h1_last_weeks"] :])]
            h1[f"{mode} {kind}"] = decay.h1_statistic(
                model, last, m["bootstrap_n"], cfg["seed"]
            ) | {"threshold": model.threshold}
        weekly = pd.concat(weekly, ignore_index=True).assign(
            run_id="decay", benign_status=prov["status"], benign_source=prov["source"]
        )
        res = repo_path(cfg["paths"]["results"])
        res.mkdir(parents=True, exist_ok=True)
        weekly.to_parquet(res / "weekly_metrics.parquet", index=False)
        figs = repo_path(cfg["paths"]["figures"])
        figs.mkdir(parents=True, exist_ok=True)
        figure(weekly, figs / "decay_curve.png", prov["status"])
        facts = {"provenance": prov, "h1": h1, "primary": f"{RUNS[0][0]} {RUNS[0][1]}"}
        (res / "hypothesis_h1.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        out = repo_path("reports")
        (out / "decay.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "decay.md").write_text(render(facts, weekly))
        p = h1[facts["primary"]]
        log.info(
            "H1 %s: %.3f [%.3f, %.3f] supported=%s",
            facts["primary"],
            p["value"],
            p["ci_lo"],
            p["ci_hi"],
            p["supported"],
        )


def render(f: dict, weekly: pd.DataFrame) -> str:
    p = f["provenance"]
    h1 = pd.DataFrame(f["h1"]).T.reset_index(names="run")[
        ["run", "r_val", "recall_last", "value", "ci_lo", "ci_hi", "supported", "n_last_phish"]
    ]
    summary = (
        weekly.groupby(["mode", "model"], sort=False)
        .agg(
            weeks=("week_key", "size"),
            recall_first=("recall_fixed", "first"),
            recall_median=("recall_fixed", "median"),
            recall_last=("recall_fixed", "last"),
            fpr_median=("fpr_fixed", "median"),
            recall_at_1fpr_median=("recall_at_1fpr", "median"),
        )
        .reset_index()
    )
    return "\n".join(
        [
            "# Step 6: models and decay (H1)",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
            f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
            "",
            "H1: a classifier trained once (first 8 weeks) loses recall at its fixed 1% FPR "
            "threshold. Statistic: validation recall minus recall over the last "
            "13 weeks; supported if the 95% CI is above 0. Primary run: "
            f"**{f['primary']}**.",
            "",
            markdown_table(h1, digits=3),
            "## Weekly recall",
            "",
            markdown_table(summary, digits=3),
            "![decay curve](figures/decay_curve.png)",
            "",
        ]
    )


if __name__ == "__main__":
    main()
