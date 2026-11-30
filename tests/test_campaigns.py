import pandas as pd

from src.campaigns import (
    campaign_groups,
    campaign_report,
    lock_to_earliest,
    lsh_params,
    minhash_signatures,
    shingle_ids,
)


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


def test_near_duplicates_group_and_unrelated_stay_apart():
    base = "http://secure-login-verify.example.xyz/account/update/index.php?session="
    family = [base + f"{i:06d}" for i in range(30)]
    other = [f"https://shop{i}.example{i}.org/{w}/item" for i, w in enumerate("abcdefghij")]
    g = campaign_groups(pd.Series(family + other), shingle=4, threshold=0.85, num_perm=128, seed=0)
    assert g[:30].nunique() == 1
    assert g[30:].nunique() == 10 and not set(g[30:]) & set(g[:30])


def test_minhash_estimates_jaccard():
    def shingles(u, k=4):
        return {u[i : i + k] for i in range(len(u) - k + 1)}

    a = "http://paypal-account-verify.xyz/login/step1?id=12345"
    b = "http://paypal-account-verify.xyz/login/step2?id=99999"
    sig = minhash_signatures(pd.Series([a, b]), 4, 256, seed=1)
    exact = len(shingles(a) & shingles(b)) / len(shingles(a) | shingles(b))
    assert abs((sig[0] == sig[1]).mean() - exact) < 0.08


def test_shingles_never_cross_urls_and_short_urls_get_one():
    ids, owner = shingle_ids(pd.Series(["abcde", "xy"]), 4)
    assert owner.tolist() == [0, 0, 1]
    assert ids[0] == int.from_bytes(b"abcd", "big") and ids[2] == int.from_bytes(
        b"xy\0\0", "big"
    )  # zero-padded to k


def test_lsh_params_fit_num_perm():
    bands, rows = lsh_params(0.85, 128)
    assert bands * rows <= 128 and 0.75 < (1 / bands) ** (1 / rows) < 0.95
