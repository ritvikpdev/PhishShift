"""benign.py on synthetic Tranco lists, collinfo and Common Crawl index blocks (no network)."""

import gzip
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src import benign, net

BLOCK_SIZE = 1000


def _cdx(surt, path, status="200", mime="text/html", url=None):
    payload = {"url": url or f"https://example.test{path}", "mime": mime, "status": status}
    if mime == "text/html":
        payload["mime-detected"] = "text/html"
    return f"{surt} 20241010000000 {json.dumps(payload)}"


BLOCKS = [
    [
        _cdx("com,alpha)/", "/"),
        _cdx("com,alpha)/a", "/a"),
        _cdx("com,alpha)/b", "/b", status="404"),
        _cdx("com,alpha)/c", "/c", mime="image/png"),
        _cdx("com,alpha)/d", "/d"),
        _cdx("com,alpha)/d", "/d"),  # second capture of the same page
    ],
    [
        _cdx("com,alpha)/e?q=1", "/e?q=1"),
        'com,alpha)/f 20241010000000 {"url": "https://alpha.com/caf\\u00e9", "mime": "text/html", '
        '"status": "200"}',
        _cdx("com,alpha,blog)/x", "/x"),  # subdomain: not the panel domain
        _cdx("com,beta)/", "/"),
    ],
    [_cdx("org,beta)/", "/"), _cdx("org,beta)/p", "/p")],
]
CLUSTER = pd.DataFrame(
    {
        "surt": ["com,alpha)/", "com,alpha)/e", "org,beta)/"],
        "file": "cdx-00000.gz",
        "offset": [i * BLOCK_SIZE for i in range(3)],
        "length": BLOCK_SIZE,
    }
)


@pytest.fixture
def cfg(tmp_path):
    return {
        "seed": 42,
        "benign": {"max_blocks_per_domain": 5, "urls_per_domain": 2},
        "sources": {
            "cc_data": "https://data.commoncrawl.org",
            "cc_collinfo": "https://index.commoncrawl.org/collinfo.json",
            "tranco_date_api": "https://tranco-list.eu/api/lists/date/{yyyymmdd}",
        },
        "paths": {
            "raw": str(tmp_path / "raw"),
            "interim": str(tmp_path / "interim"),
            "http_cache": str(tmp_path / "cache"),
            "data_log": str(tmp_path / "raw" / "data_log.csv"),
        },
    }


@pytest.fixture
def fake_blocks(monkeypatch):
    calls = []

    def fake_fetch(url, cfg, *, cache=None, headers=None):
        start = int(headers["Range"].removeprefix("bytes=").split("-")[0])
        calls.append(start // BLOCK_SIZE)
        return gzip.compress("\n".join(BLOCKS[start // BLOCK_SIZE]).encode())

    monkeypatch.setattr(net, "fetch", fake_fetch)
    return calls


@pytest.mark.parametrize(
    ("domain", "prefix"),
    [("WWW.Example.COM.", "com,example)/"), ("a.b.co.uk", "uk,co,b,a)/"), ("x.org", "org,x)/")],
)
def test_surt_prefix(domain, prefix):
    assert benign.surt_prefix(domain) == prefix


def test_blocks_for_prefix():
    surts = CLUSTER["surt"].to_numpy(dtype=object)
    assert list(benign.blocks_for_prefix(surts, "com,alpha)/")) == [0, 1]
    assert list(benign.blocks_for_prefix(surts, "org,beta)/")) == [1, 2]
    assert list(benign.blocks_for_prefix(surts, "net,missing)/")) == [1]
    assert list(benign.blocks_for_prefix(surts, "aaa,first)/")) == []  # sorts before every key


def test_plan_blocks_caps_blocks_per_domain():
    plan = benign.plan_blocks(pd.Series(["alpha.com", "beta.org"]), CLUSTER, max_blocks=1, seed=0)
    assert plan.groupby("domain").size().to_dict() == {"alpha.com": 1, "beta.org": 1}


def test_cc_urls_from_index_filters_dedupes_and_caps(cfg, fake_blocks):
    domains = pd.Series(["alpha.com", "beta.org", "missing.net"])
    out = benign.cc_urls_from_index("CC-TEST", domains, CLUSTER, cfg, seed=1)
    assert sorted(set(fake_blocks)) == [0, 1, 2]
    assert len(fake_blocks) == 3  # each block fetched once even when domains share it
    alpha = out[out["domain"] == "alpha.com"]
    assert len(alpha) == 2 and alpha["non_root"].all()  # capped at 2, non-root first
    assert set(alpha["n_candidates"]) == {5}  # /, /a, /d, /e?q=1, /f
    assert not out["surt"].str.contains("blog").any()
    assert set(out.loc[out["domain"] == "beta.org", "surt"]) == {"org,beta)/", "org,beta)/p"}
    assert "missing.net" not in set(out["domain"])
    assert (out["crawl_id"] == "CC-TEST").all()


def test_cc_urls_from_index_decodes_json_escapes(cfg, fake_blocks):
    cfg["benign"]["urls_per_domain"] = 10
    out = benign.cc_urls_from_index("CC-TEST", pd.Series(["alpha.com"]), CLUSTER, cfg, seed=1)
    assert "https://alpha.com/café" in set(out["url"])


def test_cc_urls_from_index_is_seeded(cfg, fake_blocks):
    domains = pd.Series(["alpha.com"])
    a = benign.cc_urls_from_index("CC-TEST", domains, CLUSTER, cfg, seed=3)
    b = benign.cc_urls_from_index("CC-TEST", domains, CLUSTER, cfg, seed=3)
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))


def _tranco(n=2000):
    return pd.DataFrame({"rank": np.arange(1, n + 1), "domain": [f"d{i}.com" for i in range(n)]})


def test_sample_panel_redistributes_small_buckets():
    panel = benign.sample_panel(_tranco(), n=100, buckets=[10, 100, 1000, 2000], seed=0)
    counts = panel["bucket"].value_counts().to_dict()
    assert counts == {"1-10": 10, "11-100": 30, "101-1000": 30, "1001-2000": 30}
    assert panel["domain"].is_unique


def test_sample_panel_is_seeded():
    a = benign.sample_panel(_tranco(), 40, [100, 2000], seed=1)
    b = benign.sample_panel(_tranco(), 40, [100, 2000], seed=1)
    c = benign.sample_panel(_tranco(), 40, [100, 2000], seed=2)
    assert a.equals(b) and not a.equals(c)


def test_sample_panel_too_large_raises():
    with pytest.raises(ValueError):
        benign.sample_panel(_tranco(50), n=100, buckets=[10, 100], seed=0)


def test_assign_groups_stratified_and_stable():
    panel = benign.sample_panel(_tranco(), n=200, buckets=[1000, 2000], seed=0)
    groups = benign.assign_groups(panel, train_share=0.3, seed=7)
    per_bucket = groups.eq("train").groupby(panel["bucket"]).sum().to_dict()
    assert per_bucket == {"1-1000": 30, "1001-2000": 30}
    shuffled = panel.sample(frac=1, random_state=0)
    again = benign.assign_groups(shuffled, 0.3, seed=7)
    assert again.reindex(groups.index).equals(groups)


def test_crawls_in_window_adds_neighbours():
    collinfo = [
        {"id": f"C{i}", "from": f"2025-0{i}-01T00:00:00", "to": f"2025-0{i}-11T00:00:00"}
        for i in range(1, 7)
    ] + [{"id": "OLD", "name": "no dates"}]
    df = benign.crawls_in_window(collinfo, date(2025, 3, 1), date(2025, 4, 30))
    assert list(df["crawl_id"]) == ["C2", "C3", "C4", "C5"]
    assert list(df["in_window"]) == [False, True, True, False]


def test_load_cluster_idx_parses_caches_and_logs(cfg, monkeypatch):
    rows = [
        "com,a)/ 20241001\tcdx-00000.gz\t0\t10\t1",
        "com,b)/x 20241001\tcdx-00000.gz\t10\t20\t2",
    ]
    calls = []

    def fake_download(url, dest, cfg):
        calls.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(rows) + "\n")
        return dest

    monkeypatch.setattr(net, "download_file", fake_download)
    df = benign.load_cluster_idx("CC-T", cfg)
    assert list(df.columns) == benign.CDX_COLUMNS
    assert list(df["surt"]) == ["com,a)/", "com,b)/x"] and list(df["length"]) == [10, 20]
    benign.load_cluster_idx("CC-T", cfg)  # second call reads the parquet cache
    assert len(calls) == 1
    log = pd.read_csv(cfg["paths"]["data_log"])
    assert log.loc[0, "file_name"] == "commoncrawl/CC-T/cluster.idx" and log.loc[0, "rows"] == 2


def test_load_cluster_idx_rejects_unsorted(cfg, monkeypatch):
    def fake_download(url, dest, cfg):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("com,b)/ 1\tf\t0\t1\t1\ncom,a)/ 1\tf\t1\t1\t2\n")
        return dest

    monkeypatch.setattr(net, "download_file", fake_download)
    with pytest.raises(ValueError, match="not sorted"):
        benign.load_cluster_idx("CC-U", cfg)


def test_tranco_for_date(cfg, monkeypatch):
    meta = {"list_id": "ABCDE", "available": True, "download": "https://tranco-list.eu/download/x"}
    monkeypatch.setattr(net, "fetch", lambda url, cfg, **kw: json.dumps(meta).encode())

    def fake_download(url, dest, cfg):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("1,google.com\n2,example.org\n")
        return dest

    monkeypatch.setattr(net, "download_file", fake_download)
    df = benign.tranco_for_date(date(2024, 10, 14), cfg)
    assert list(df["domain"]) == ["google.com", "example.org"]
    assert (benign.raw_dir(cfg, "tranco") / "tranco_20241014_ABCDE.csv").exists()


def test_tranco_unavailable_raises(cfg, monkeypatch):
    monkeypatch.setattr(net, "fetch", lambda url, cfg, **kw: b'{"available": false}')
    with pytest.raises(RuntimeError):
        benign.tranco_for_date(date(2024, 10, 14), cfg)


def test_fetch_pool_prunes_and_resumes(cfg, monkeypatch, tmp_path):
    present = {"C1": {"a.com", "b.com"}, "C2": {"a.com", "c.com"}, "C3": {"b.com"}}
    queried = {}

    def fake_urls(crawl, domains, cluster_idx, cfg, seed):
        queried[crawl] = sorted(domains)
        hits = sorted(set(domains) & present[crawl])
        return pd.DataFrame({"crawl_id": crawl, "domain": hits, "url": [f"u-{d}" for d in hits]})

    monkeypatch.setattr(benign, "cc_urls_from_index", fake_urls)
    monkeypatch.setattr(benign, "load_cluster_idx", lambda crawl, cfg: None)
    cfg["benign"]["prune_unfound"] = True
    panel = pd.DataFrame({"domain": ["a.com", "b.com", "c.com", "d.com"]})
    out = tmp_path / "pool"
    summary = benign.fetch_pool(["C1", "C2", "C3"], panel, cfg, seed=0, out_dir=out)
    assert queried == {
        "C1": ["a.com", "b.com", "c.com", "d.com"],
        "C2": ["a.com", "b.com"],  # c.com was not found in C1, so it is not queried
        "C3": ["a.com", "b.com"],
    }
    assert list(summary["domains_found"]) == [2, 1, 1]
    queried.clear()
    again = benign.fetch_pool(["C1", "C2", "C3"], panel, cfg, seed=0, out_dir=out)
    assert queried == {}  # every crawl resumed from its parquet
    pd.testing.assert_frame_equal(summary, again)


def test_fetch_pool_without_pruning_queries_everything(cfg, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(
        benign,
        "cc_urls_from_index",
        lambda crawl, domains, ci, cfg, seed: (
            seen.append(len(domains)) or pd.DataFrame({"domain": pd.Series([], dtype=str)})
        ),
    )
    monkeypatch.setattr(benign, "load_cluster_idx", lambda crawl, cfg: None)
    cfg["benign"]["prune_unfound"] = False
    panel = pd.DataFrame({"domain": ["a.com", "b.com"]})
    benign.fetch_pool(["C1", "C2"], panel, cfg, seed=0, out_dir=tmp_path / "p")
    assert seen == [2, 2]


def _source_fixture(cfg, monkeypatch, tmp_path):
    collinfo = [
        {"id": f"C{i}", "from": f"2024-1{i}-01T00:00:00", "to": f"2024-1{i}-11T00:00:00"}
        for i in range(3)
    ]
    monkeypatch.setattr(benign, "load_collinfo", lambda cfg: collinfo)
    tranco = pd.DataFrame({"rank": range(1, 41), "domain": [f"d{i}.com" for i in range(40)]})
    monkeypatch.setattr(benign, "tranco_for_date", lambda d, cfg: tranco)
    cfg["study"] = {"start": date(2024, 10, 1), "end": date(2024, 12, 31)}
    cfg["verify"] = {"feasibility_domains": 8, "feasibility_crawls": 2}
    cfg["benign"].update(
        panel_tranco_date=date(2024, 10, 1),
        rank_buckets=[20, 40],
        train_domain_share=0.25,
        planned_crawls=3,
        prune_unfound=True,
    )
    panel = benign.sample_panel(tranco, 8, [20, 40], cfg["seed"])
    feas = tmp_path / "interim" / "feasibility"
    feas.mkdir(parents=True)
    for crawl in ("C0", "C1"):
        pd.DataFrame(
            {
                "crawl_id": crawl,
                "domain": panel["domain"],
                "url": "https://" + panel["domain"] + f"/{crawl}",
            }
        ).to_parquet(feas / f"{crawl}.parquet")
    return panel


def test_load_benign_pool_feasibility_is_provisional(cfg, monkeypatch, tmp_path):
    _source_fixture(cfg, monkeypatch, tmp_path)
    cfg["benign"]["source"] = "feasibility"
    pool = benign.load_benign_pool(cfg)
    assert list(pool.columns) == benign.BENIGN_COLUMNS
    assert set(pool["crawl_id"]) == {"C0", "C1"} and len(pool) == 16
    assert set(pool["benign_group"]) == {"train", "eval"}
    prov = benign.benign_provenance(pool, cfg)
    assert (
        prov["status"] == "provisional" and prov["n_crawls"] == 2 and prov["n_crawls_window"] == 3
    )


def test_load_benign_pool_panel_final_only_when_every_crawl_present(cfg, monkeypatch, tmp_path):
    panel = _source_fixture(cfg, monkeypatch, tmp_path)
    cfg["benign"]["source"] = "panel"
    folder = tmp_path / "interim" / "benign" / "urls"
    folder.mkdir(parents=True)
    panel.assign(benign_group="eval").to_parquet(tmp_path / "interim" / "benign" / "panel.parquet")
    for crawl in ("C0", "C1"):
        pd.DataFrame(
            {"crawl_id": crawl, "domain": panel["domain"], "url": "u" + panel["domain"]}
        ).to_parquet(folder / f"{crawl}.parquet")
    assert benign.benign_provenance(benign.load_benign_pool(cfg), cfg)["status"] == "provisional"
    pd.DataFrame(
        {"crawl_id": "C2", "domain": panel["domain"], "url": "v" + panel["domain"]}
    ).to_parquet(folder / "C2.parquet")
    assert benign.benign_provenance(benign.load_benign_pool(cfg), cfg)["status"] == "final"


def test_load_benign_pool_panel_prunes_domains_not_in_first_crawl(cfg, monkeypatch, tmp_path):
    panel = _source_fixture(cfg, monkeypatch, tmp_path)
    cfg["benign"].update(source="panel", prune_unfound=True)
    folder = tmp_path / "interim" / "benign" / "urls"
    folder.mkdir(parents=True)
    panel.assign(benign_group="eval").to_parquet(tmp_path / "interim" / "benign" / "panel.parquet")
    first, rest = panel["domain"].iloc[:5], panel["domain"]  # C2 also has 3 unpruned domains
    for crawl, doms in (("C0", first), ("C1", first.iloc[:4]), ("C2", rest)):
        pd.DataFrame({"crawl_id": crawl, "domain": doms, "url": "u" + doms}).to_parquet(
            folder / f"{crawl}.parquet"
        )
    pool = benign.load_benign_pool(cfg)
    assert set(pool["domain"]) == set(first)
    assert pool.groupby("crawl_id").size().to_dict() == {"C0": 5, "C1": 4, "C2": 5}
    cfg["benign"]["prune_unfound"] = False
    assert len(benign.load_benign_pool(cfg)) == 5 + 4 + 8


def test_unknown_source_raises(cfg, monkeypatch, tmp_path):
    _source_fixture(cfg, monkeypatch, tmp_path)
    cfg["benign"]["source"] = "synthetic"
    with pytest.raises(ValueError, match="benign.source"):
        benign.load_benign_pool(cfg)


def test_spread_order_covers_window_coarse_to_fine():
    order = benign.spread_order(26, 9)
    assert order[:9] == [0, 25, 12, 6, 19, 3, 9, 16, 22]
    assert sorted(order) == list(range(26))  # every crawl eventually
    assert benign.spread_order(3, 9)[:3] == [0, 2, 1]


def test_reuse_projection_stationary_and_chronological(tmp_path):
    from tests.synth import small_cfg

    cfg = small_cfg(tmp_path)
    cfg["layout"] = {"train_weeks": 8, "ref_weeks": 12, "monitor_weeks": 26}
    cfg["modes"] = {
        "realistic": {"phish_per_week": 10, "benign_ratio": 10, "chronological_phish_per_week": 5}
    }

    def pool(mids):
        return pd.DataFrame(
            {
                "crawl_id": [c for c in mids for _ in range(1000)],
                "crawl_midpoint": [
                    pd.Timestamp(mids[c], tz="UTC") for c in mids for _ in range(1000)
                ],
                "benign_group": "eval",
            }
        )

    three = benign.reuse_projection(
        pool({"A": "2024-10-09", "B": "2025-10-09", "C": "2026-10-09"}), cfg
    )
    r = three.set_index("background")["reuse"]
    assert r["stationary"] == round((12 + 26) * 100 / 3000, 2)  # 1.27
    demand = (107 - 8) * 50  # weeks after the first training window x benign per week
    assert demand / 3000 <= r["chronological"] <= demand / 1000
    one = benign.reuse_projection(pool({"A": "2024-10-09"}), cfg).set_index("background")["reuse"]
    assert one["chronological"] == round(demand / 1000, 2)  # all demand on the only crawl


def test_host_range_includes_subdomains_but_not_lookalike_domains():
    keys = np.array(
        sorted(
            [
                "com,example)/a",
                "com,example,blog)/x",
                "com,example,docs,api)/y",
                "com,example-shop)/z",
                "com,examplez)/w",
                "com,exampl)/v",
            ]
        ),
        dtype=object,
    )
    lo, hi = benign.host_range("example.com", include_subdomains=True)
    inside = [k for k in keys if lo <= k < hi]
    assert inside == ["com,example)/a", "com,example,blog)/x", "com,example,docs,api)/y"]
    lo, hi = benign.host_range("example.com", include_subdomains=False)
    assert [k for k in keys if lo <= k < hi] == ["com,example)/a"]


def test_host_matches():
    host = pd.Series(["com,example", "com,example,blog", "com,example-shop", "com,examplez"])
    root = pd.Series(["com,example"] * 4)
    assert benign.host_matches(host, root, True).tolist() == [True, True, False, False]
    assert benign.host_matches(host, root, False).tolist() == [True, False, False, False]


def test_cc_urls_from_index_with_subdomains(cfg, fake_blocks):
    cfg["benign"]["urls_per_domain"] = 20
    cfg["benign"]["include_subdomains"] = True
    out = benign.cc_urls_from_index("CC-TEST", pd.Series(["alpha.com"]), CLUSTER, cfg, seed=1)
    assert "com,alpha,blog)/x" in set(out["surt"])  # subdomain page now collected
    cfg["benign"]["include_subdomains"] = False
    out = benign.cc_urls_from_index("CC-TEST", pd.Series(["alpha.com"]), CLUSTER, cfg, seed=1)
    assert not out["surt"].str.contains("blog").any()


def test_fetch_parts_cover_the_planned_crawls_once():
    from src.config import load_config

    cfg = load_config()
    parts = {int(k): v for k, v in cfg["benign"]["fetch_parts"].items()}
    flat = [c for v in parts.values() for c in v]
    assert len(flat) == len(set(flat)) == cfg["benign"]["planned_crawls"]
    assert sorted(parts) == [1, 2, 3] and all(len(v) == 3 for v in parts.values())
    first = parts[1][0]
    assert benign.part_crawls(cfg, 1) == parts[1]
    for p in (2, 3):
        assert benign.part_crawls(cfg, p) == [first, *parts[p]]
    with pytest.raises(ValueError):
        benign.part_crawls(cfg, 4)


def test_fetch_restarts_after_cooldown_then_gives_up(monkeypatch):
    import pandas as pd
    import pytest

    from scripts import run_04_fetch_benign as run04
    from src import net

    calls, sleeps = [], []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise net.FetchError("503")
        return pd.DataFrame({"urls": [1]})

    monkeypatch.setattr(run04.benign, "fetch_pool", flaky)
    monkeypatch.setattr(run04.time, "sleep", sleeps.append)
    cfg = {"seed": 0, "benign": {"fetch_restarts": 5, "fetch_cooldown_sec": 300}}
    out = run04.fetch_with_restarts(["c"], None, cfg, None)
    assert len(out) == 1 and len(calls) == 3 and sleeps == [300, 300]
    cfg["benign"]["fetch_restarts"] = 1
    calls.clear()
    monkeypatch.setattr(
        run04.benign, "fetch_pool", lambda *a, **k: (_ for _ in ()).throw(net.FetchError("503"))
    )
    with pytest.raises(net.FetchError):
        run04.fetch_with_restarts(["c"], None, cfg, None)


def test_chosen_crawls_start_from_the_first_crawl():
    from src.config import load_config

    cfg = load_config()
    parts = {int(k): v for k, v in cfg["benign"]["fetch_parts"].items()}
    first, other = parts[1][0], parts[3][1]
    assert benign.chosen_crawls(cfg, [other]) == [first, other]
    assert benign.chosen_crawls(cfg, [other, first, other]) == [first, other]
    with pytest.raises(ValueError):
        benign.chosen_crawls(cfg, ["CC-MAIN-1999-01"])
