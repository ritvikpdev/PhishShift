"""All signals on slices and references (design step 8).

Chronological realistic run (logreg trained on the first 8 weeks, anchor = their monitored
stream) and one stationary realistic run: a signal table for every week after the anchor,
data/processed/results/radar_signals.parquet. Report: reports/signals.md (provisional while the
benign panel downloads).
"""

import json

import pandas as pd
from scipy import sparse

from src import benign, models, radar
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.streams import drop_labels

log = get_logger("run_08")


def stream(cfg: dict, background: str, mode: str, view: str) -> pd.DataFrame:
    path = repo_path(cfg["paths"]["processed"]) / "streams" / background / mode / view
    df = pd.read_parquet(path)
    col = "synthetic_week" if background == "stationary" else "week_key"
    return df.assign(**{col: df[col].astype("int64")})


def signal_table(cfg: dict, background: str, mode: str, kind: str) -> pd.DataFrame:
    """Train, fit the reference on the anchor weeks, cache rows once, aggregate every later week."""
    col = "synthetic_week" if background == "stationary" else "week_key"
    train = stream(cfg, background, mode, "training")
    mon = stream(cfg, background, mode, "monitored")
    weeks = sorted(mon[col].unique())
    n_train = cfg["layout"]["train_weeks"]
    model = models.train(train, kind, cfg, cfg["seed"])
    rules = radar.fit_rules(train, cfg)
    anchor = drop_labels(mon[mon[col].isin(weeks[:n_train])])
    ref = radar.Reference.fit(anchor, model, rules, cfg, mode)
    later = drop_labels(mon[mon[col].isin(weeks[n_train:])]).reset_index(drop=True)
    rows, grams = radar.row_cache(ref, later)
    all_rows = pd.concat([ref.anchor_rows, rows], ignore_index=True)
    all_grams = sparse.vstack([ref.anchor_ngrams, grams], format="csr")
    urls = pd.concat([anchor["url"], later["url"]], ignore_index=True)
    table = radar.run_signals(ref, all_rows, all_grams, urls, weeks[n_train:])
    phase = {
        w: ("reference" if i < cfg["layout"]["ref_weeks"] else "monitored")
        for i, w in enumerate(weeks[n_train:])
    }
    return table.assign(
        phase=table[col].map(phase), background=background, mode=mode, model=kind
    ).rename(columns={col: "week"})


def main() -> None:
    cfg = load_config()
    with track("08_signals", repo_path(cfg["paths"]["runtime"])):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        tables = [
            signal_table(cfg, "chronological", "realistic", "logreg"),
            signal_table(cfg, "stationary", "realistic", "logreg"),
        ]
        table = pd.concat(tables, ignore_index=True).assign(
            run_id="signals", benign_status=prov["status"], benign_source=prov["source"]
        )
        res = repo_path(cfg["paths"]["results"])
        res.mkdir(parents=True, exist_ok=True)
        table.to_parquet(res / "radar_signals.parquet", index=False)
        summary = (
            table.groupby(["background", "slice", "reference", "phase"])[list(radar.SIGNALS)]
            .median()
            .reset_index()
        )
        counts = table.groupby("background")["week"].nunique().to_dict()
        facts = {"provenance": prov, "weeks": counts, "rows": int(len(table))}
        out = repo_path("reports")
        (out / "signals.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        p = prov
        (out / "signals.md").write_text(
            "\n".join(
                [
                    "# Step 8: signals on slices and references",
                    "",
                    f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} of "
                    f"{p['n_crawls_window']} crawls). Provisional numbers are not findings.",
                    "",
                    f"Signal table: {len(table):,} rows (week x slice x reference); weeks per "
                    f"background: {counts}. Medians over reference and monitored weeks:",
                    "",
                    markdown_table(summary, digits=4),
                    "S4 is undefined for the whole stream; B1-B3 are whole-stream, anchor-only "
                    "baselines; E1 is whole-stream. Signals read only url_key, url and the week "
                    "(tests/test_signals.py).",
                    "",
                ]
            )
        )
        log.info("signal table: %d rows", len(table))


if __name__ == "__main__":
    main()
