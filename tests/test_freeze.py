import json

from src import freeze


def test_manifest_hashes_outputs_and_inputs_and_detects_changes(tmp_path):
    inp = tmp_path / "data" / "r.parquet"
    out = tmp_path / "reports" / "fig.png"
    inp.parent.mkdir()
    out.parent.mkdir()
    inp.write_bytes(b"results")
    out.write_bytes(b"figure")
    m = freeze.manifest({out: [inp]}, tmp_path, {"status": "provisional", "source": "x"}, "abc")
    assert m["frozen"] is False and m["commit"] == "abc"
    f = m["files"][0]
    assert f["path"] == "reports/fig.png" and f["inputs"][0]["path"] == "data/r.parquet"
    assert f["sha256"] == freeze.sha256(out) and len(f["sha256"]) == 64
    assert freeze.manifest({out: []}, tmp_path, {"status": "final"}, "abc")["frozen"] is True
    path = tmp_path / "manifest.json"
    freeze.write_manifest(m, path)
    assert json.loads(path.read_text())["files"][0]["bytes"] == 6
    assert freeze.check_manifest(path, tmp_path)["ok"].all()
    inp.write_bytes(b"changed")
    chk = freeze.check_manifest(path, tmp_path).set_index("path")["ok"]
    assert not chk["data/r.parquet"] and chk["reports/fig.png"]


def test_git_commit_outside_a_repo(tmp_path):
    assert freeze.git_commit(tmp_path) == "unknown"


def _report():
    import pandas as pd

    rows = [
        (
            "H1",
            "validation recall minus last-13-week recall",
            0.088,
            0.045,
            0.129,
            True,
            "provisional; primary run realistic logreg",
        ),
        ("H1 (replication)", "same", 0.049, -0.03, 0.13, False, "provisional; 41 usable weeks"),
        (
            "H1 (sensitivity: uci benign)",
            "same",
            None,
            None,
            None,
            False,
            "provisional; skipped: 0 in scope",
        ),
        (
            "H2",
            "baseline:b1 minus LF censored delay (weeks)",
            2.0,
            0.7,
            3.2,
            True,
            "provisional; Holm p 0.012",
        ),
        (
            "H2",
            "baseline:b3 minus LF censored delay (weeks)",
            -0.7,
            -1.6,
            0.1,
            False,
            "provisional; Holm p 0.200",
        ),
        (
            "H2 (all baselines)",
            "LF faster than every baseline",
            None,
            None,
            None,
            False,
            "provisional; 240 injected runs",
        ),
        (
            "H4 (themes)",
            "share of step runs whose family a theme recovers",
            0.53,
            None,
            None,
            False,
            "provisional; target 0.8; 90 runs",
        ),
        (
            "H4 (budget)",
            "novelty minus random recall recovered",
            1.2,
            0.8,
            1.4,
            True,
            "provisional; 3 pairs",
        ),
        (
            "H4 (budget, overall)",
            "novelty or pattern beats random",
            None,
            None,
            None,
            False,
            "provisional; recovery undefined in 660 of 735 runs",
        ),
    ]
    cols = ["hypothesis", "statistic", "value", "ci_lo", "ci_hi", "supported", "notes"]
    return pd.DataFrame(rows, columns=cols)


def test_readable_hypotheses_plain_names_and_small_samples():
    r = freeze.readable_hypotheses(_report(), min_pairs=10)
    assert r.loc[3, "Measure"].startswith("B1 minus LF")
    assert r.loc[0, "Result"] == "0.088 (95% CI 0.045 to 0.129)"
    assert r.loc[6, "Result"] == "53%"
    assert r.loc[7, "Verdict"] == "too few runs to judge (3 pairs)"
    assert r.loc[2, "Verdict"] == "skipped"
    assert not r["Note"].str.contains("provisional").any()


def test_headline_carries_caveats():
    h = freeze.headline(_report(), min_pairs=10).set_index("key")
    assert h.loc["H1", "verdict"] == "supported"
    assert "does not hold on Phishing.Database" in h.loc["H1", "caveat"]
    assert "skipped with UCI benign" in h.loc["H1", "caveat"]
    assert h.loc["H2", "caveat"].startswith("faster than 1 of 2 baselines (not B3)")
    assert h.loc["H4 labels", "verdict"] == "too few runs to judge"


def test_headline_names_excluded_baselines():
    import pandas as pd

    r = _report()
    extra = r.iloc[[3]].assign(
        statistic="baseline:s2 minus LF censored delay (weeks)",
        supported=False,
        notes="provisional; Holm p 0.001; not computable (constant on the null): excluded",
    )
    r = pd.concat([r.iloc[:4], extra, r.iloc[4:]], ignore_index=True)
    caveat = freeze.headline(r, min_pairs=10).set_index("key").loc["H2", "caveat"]
    assert caveat.startswith("faster than 1 of 2 baselines (not B3); S2 excluded: constant")


def test_theme_outcomes_and_reliable_rates():
    import numpy as np
    import pandas as pd

    th = pd.DataFrame(
        {
            "lf_alarm": [False, True, True, True, True],
            "best_theme_items": [None, None, "A", "B", "C"],
            "best_theme_precision": [np.nan, 0.0, 0.9, 0.96, 0.2],
            "recovered": [False, False, True, False, False],
        }
    )
    out = freeze.theme_outcomes(th, 0.5)
    assert out["outcome"].tolist() == [
        "no LF alarm",
        "alarm, no significant theme",
        "recovered",
        "precise theme, but none of the family's signature items",
        "theme is mostly other traffic",
    ]
    assert out.loc[0, "best_theme_items"] == "-"
    pol = pd.DataFrame(
        {
            "policy": ["static", "weekly"],
            "fpr_mean": [0.21, 0.01],
            "recall_at_1fpr_mean": [0.55, 0.7],
            "benign_per_week": [1174, 3],
        }
    )
    r = freeze.reliable_rates(pol, 100)
    assert r.loc[0, "fpr_mean"] == 0.21 and np.isnan(r.loc[1, "fpr_mean"])
    assert r.loc[1, "rate_note"].startswith("only 3") and r.loc[0, "rate_note"] == ""
    assert freeze.plain("baseline:b3 minus LF") == "B3 minus LF"
