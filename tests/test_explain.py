import numpy as np
import pandas as pd

from src import explain, patterns


def _tx():
    family = [frozenset({"TLD=xyz", "KW=login", "PATH_TOK=verify"})] * 30
    normal = [frozenset({"TLD=com", "PATH_TOK=news"})] * 70
    return family + normal


def test_group_themes_merges_overlapping_patterns():
    tx = _tx()
    ep = pd.DataFrame(
        {"itemsets": [frozenset({"TLD=xyz"}), frozenset({"KW=login"}), frozenset({"TLD=com"})]}
    )
    themes = explain.group_themes(ep, tx, jaccard=0.5, examples=3)
    assert len(themes) == 2
    big = themes.iloc[0]
    assert set(big["items"]) == {"TLD=com"} or set(big["items"]) == {"TLD=xyz", "KW=login"}
    xyz = themes[themes["items"].map(lambda i: "TLD=xyz" in i)].iloc[0]
    assert xyz["n_patterns"] == 2 and len(xyz["rows"]) == 30 and xyz["share"] == 0.3
    assert len(xyz["example_rows"]) == 3


def test_family_signature_ranks_growth():
    anchor = [frozenset({"TLD=com", "PATH_TOK=news"})] * 95 + [frozenset({"TLD=xyz"})] * 5
    donors = [frozenset({"TLD=xyz", "KW=login"})] * 50
    sig = explain.family_signature(donors, anchor, 2)
    assert sig[0] == "KW=login" and "TLD=xyz" in sig


def test_theme_recovered_needs_signature_and_precision():
    tx = _tx()
    ep = pd.DataFrame({"itemsets": [frozenset({"TLD=xyz"}), frozenset({"KW=login"})]})
    themes = explain.group_themes(ep, tx, 0.5, 3)
    injected = np.r_[np.ones(30, bool), np.zeros(70, bool)]
    assert explain.theme_recovered(themes, ["KW=login"], injected, 0.5)
    assert not explain.theme_recovered(themes, ["TLD=com"], injected, 0.5)  # no signature item
    assert not explain.theme_recovered(
        themes, ["KW=login"], np.zeros(100, bool), 0.5
    )  # not injected


def test_end_to_end_emerging_theme():
    ref = [frozenset({"TLD=com", "PATH_TOK=news"})] * 200
    now = _tx()
    ep = patterns.emerging_patterns(ref, now, 0.05, 5, 5, 2)
    sig = explain.significant_patterns(ep, 0.05)
    themes = explain.group_themes(sig, now, 0.5, 3)
    assert any("KW=login" in t for t in themes["items"])


def test_positional_weeks_maps_iso_keys_in_order():
    import pandas as pd

    from src import experiment

    df = pd.DataFrame({"week_key": [202552, 202601, 202552, 202603, 202610]})
    out = experiment.positional_weeks(df, [202552, 202601, 202603])
    assert out["synthetic_week"].tolist() == [1, 2, 1, 3]  # 202610 is not a listed week
