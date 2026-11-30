"""`make skeleton` logic on a tiny synthetic fixture (the integration test)."""

import json
import time

import pandas as pd

from src.skeleton import run_skeleton
from tests.synth import benign_frame, feed_repo, small_cfg


def test_skeleton_end_to_end_on_fixture(tmp_path):
    cfg = small_cfg(tmp_path)
    t0 = time.perf_counter()
    repo = feed_repo(
        tmp_path / "feed",
        cfg["study"]["start"].isoformat(),
        days=16 * 7,
        per_snapshot=30,
        new_per_snapshot=8,
        seed=0,
    )
    benign = benign_frame(80, 20, [("CC-A", "2024-10-09"), ("CC-B", "2024-11-12")], seed=0)
    table = run_skeleton(cfg, repo, benign, tmp_path / "out")
    assert time.perf_counter() - t0 < 120

    monitored = table[table["phase"] == "monitored"]
    assert len(monitored) == 8 and monitored.index[0] == 202450 and monitored.index[-1] == 202505
    for col in ("recall_fixed", "recall_at_1fpr", "s1", "b1", "cusum_s1", "alarm_s1", "cusum_b1"):
        assert col in table.columns and monitored[col].notna().all(), col
    assert (monitored["n_phish"] == cfg["skeleton"]["phish_per_week"]).all()

    out = tmp_path / "out"
    summary = json.loads((out / "summary.json").read_text())
    assert summary["budget_retrain"]["labels"] > 0 and len(summary["weeks"]) == 16
    md = (out / "weekly_table.md").read_text()
    assert md.startswith("Benign data: **provisional**")  # provenance travels with the numbers
    table_lines = [line for line in md.splitlines() if line.startswith("|")]
    assert len(table_lines) == 2 + 8  # header, separator, 8 monitored weeks
    assert summary["benign_provenance"]["status"] == "provisional"
    assert "://" not in md and "://" not in (out / "emerging_patterns.csv").read_text()
    assert pd.read_csv(out / "weekly_table.csv")["week_key"].tolist()[0] == 202446
