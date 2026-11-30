import pandas as pd

from src.campaigns import campaign_groups, campaign_report, lock_to_earliest


def test_lock_to_earliest_moves_whole_campaign():
    df = pd.DataFrame(
        {
            "url": ["a", "b", "c"],
            "campaign": [0, 0, 1],
            "first_seen": pd.to_datetime(
                ["2024-10-15T00:00Z", "2024-11-01T00:00Z", "2024-11-02T00:00Z"]
            ),
        }
    )
    out = lock_to_earliest(df)
    assert out["week_key"].tolist() == [202442, 202442, 202444]
    assert out["weeks_spanned"].tolist() == [2, 2, 1]
    rep = campaign_report(out, top_n=1)
    assert rep.loc[0, "campaign"] == 0 and rep.loc[0, "size"] == 2
    assert abs(rep.loc[0, "share"] - 2 / 3) < 1e-12


def test_skeleton_campaigns_are_exact_duplicates():
    urls = pd.Series(["x", "y", "x"])
    g = campaign_groups(urls, shingle=4, threshold=0.85, num_perm=128, seed=0)
    assert g[0] == g[2] != g[1]
