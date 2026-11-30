"""DuckDB star schema (design section 3): one fact row per URL observation."""

import numpy as np
import pandas as pd

from src.features import split_url
from src.log import get_logger
from src.url_parser import componentize

log = get_logger("warehouse")

DDL = """
CREATE TABLE dim_source (source_key SMALLINT PRIMARY KEY, source_name VARCHAR, class_kind VARCHAR,
  collection_method VARCHAR);
CREATE TABLE dim_week (week_key INTEGER PRIMARY KEY, week_start DATE, study_week INTEGER,
  quarter VARCHAR, crawl_a VARCHAR, crawl_b VARCHAR, blend_weight_a DOUBLE);
CREATE TABLE dim_domain (domain_key BIGINT PRIMARY KEY, registered_domain VARCHAR, tld VARCHAR,
  domain_identity VARCHAR, is_shared_host BOOLEAN, tranco_rank_bucket VARCHAR, benign_group VARCHAR,
  creation_date DATE, first_cert_date DATE, enrichment_status VARCHAR);
CREATE TABLE dim_url (url_key BIGINT PRIMARY KEY, url_canonical VARCHAR UNIQUE, scheme VARCHAR,
  subdomain VARCHAR, path VARCHAR, query VARCHAR, fragment VARCHAR, port INTEGER,
  url_length INTEGER);
CREATE TABLE dim_campaign (campaign_key BIGINT PRIMARY KEY, n_urls INTEGER,
  earliest_week_key INTEGER, weeks_spanned INTEGER, family_id INTEGER);
CREATE TABLE fact_url_observation (obs_id BIGINT PRIMARY KEY, url_key BIGINT, domain_key BIGINT,
  week_key INTEGER, source_key SMALLINT, campaign_key BIGINT, label TINYINT, first_seen TIMESTAMP,
  last_seen TIMESTAMP, n_snapshots INTEGER, crawl_id VARCHAR);
CREATE TABLE canary_labels (run_id VARCHAR, week_key INTEGER, url_key BIGINT, canary_kind VARCHAR,
  score_band INTEGER, label_observed TINYINT, label_true TINYINT);
"""
SOURCES = {
    "OpenPhish": ("phish", "git snapshots"),
    "Phishing.Database": ("phish", "git snapshots"),
    "CommonCrawl": ("benign", "index files"),
}


def create_schema(con) -> None:
    """Create every table of the star schema."""
    con.execute(DDL)


def _key(values: pd.Series) -> np.ndarray:
    """Stable signed 64-bit key from strings."""
    return pd.util.hash_pandas_object(values.astype(str), index=False).to_numpy().view("int64")


def _identities(comp: pd.DataFrame, shared_hosts: list[str]) -> tuple[pd.Series, pd.Series]:
    """Vectorised `url_parser.domain_identity`: full host on shared platforms, else registered."""
    host = comp["host"]
    shared = pd.Series(False, index=comp.index)
    for s in shared_hosts:
        shared |= host.eq(s) | host.str.endswith("." + s)
    return host.where(shared, comp["registered_domain"]), shared


def _components(urls: pd.Series) -> pd.DataFrame:
    return pd.DataFrame(list(urls.map(componentize)), index=urls.index)


def week_blend(cfg: dict, crawls: pd.DataFrame) -> pd.DataFrame:
    """All study weeks with the two crawls nearest each week's midpoint and the blend weight."""
    start = pd.Timestamp(cfg["study"]["start"])
    end = pd.Timestamp(cfg["study"]["end"])
    mondays = pd.date_range(start - pd.Timedelta(days=start.weekday()), end, freq="W-MON")
    iso = mondays.isocalendar()
    wk = pd.DataFrame(
        {
            "week_key": (
                iso["year"].astype("int64") * 100 + iso["week"].astype("int64")
            ).to_numpy(),
            "week_start": mondays.date,
            "study_week": np.arange(1, len(mondays) + 1),
            "quarter": [f"{d.year}Q{(d.month - 1) // 3 + 1}" for d in mondays],
        }
    )
    if crawls.empty:
        return wk.assign(crawl_a=None, crawl_b=None, blend_weight_a=np.nan)
    c = crawls.sort_values("crawl_midpoint").reset_index(drop=True)
    mids = c["crawl_midpoint"].dt.tz_localize(None).to_numpy()
    t = (mondays + pd.Timedelta(days=3.5)).to_numpy()
    after = np.searchsorted(mids, t).clip(0, len(c) - 1)
    before = (np.searchsorted(mids, t) - 1).clip(0, len(c) - 1)
    span = (mids[after] - mids[before]).astype("timedelta64[s]").astype(float)
    to_after = (mids[after] - t).astype("timedelta64[s]").astype(float)
    weight_a = np.where(span > 0, to_after / np.where(span > 0, span, 1), 1.0).clip(0, 1)
    return wk.assign(
        crawl_a=c["crawl_id"].to_numpy()[before],
        crawl_b=c["crawl_id"].to_numpy()[after],
        blend_weight_a=weight_a,
    )


def path_bearing(df: pd.DataFrame, what: str) -> pd.DataFrame:
    """Rows whose URL has a non-root path or a query (study scope, decided 2026-11-30)."""
    parts = split_url(df["url"])
    keep = ~(parts["path"].isin(["", "/"]) & parts["query"].eq(""))
    log.info("scope %s: %d in, %d dropped (root-only URL)", what, len(df), (~keep).sum())
    return df[keep]


def load_star_schema(con, phish: pd.DataFrame, benign: pd.DataFrame, cfg: dict) -> None:
    """Load phishing and benign observations into the schema.

    phish: url (canonical), first_seen, last_seen, n_snapshots, campaign, week_key, weeks_spanned,
    source_name. benign: url (canonical), domain, crawl_id, crawl_midpoint, benign_group, bucket,
    source_name, optionally family_id (campaigns take their URLs' most common family). With
    `scope.path_bearing_only`, root-only URLs of both classes are dropped first.
    Benign URLs keep their earliest crawl; benign domains whose identity ever appears as a phishing
    identity are dropped.
    """
    shared = cfg["shared_hosts"]
    if cfg["scope"]["path_bearing_only"]:
        phish, benign = path_bearing(phish, "phishing"), path_bearing(benign, "benign")
    p = phish.reset_index(drop=True).copy()
    b = benign.reset_index(drop=True).copy()
    pc, bc = _components(p["url"]), _components(b["url"])
    p["identity"], p["is_shared"] = _identities(pc, shared)
    b["identity"], b["is_shared"] = _identities(bc, shared)

    clash = b["identity"].isin(set(p["identity"]))
    n_in = len(b)
    b, bc = b[~clash], bc[~clash]
    log.info("benign: %d in, %d dropped (identity also seen as phishing)", n_in, clash.sum())
    order = b["crawl_midpoint"].argsort(kind="stable")
    b, bc = b.iloc[order], bc.iloc[order]
    first = ~b["url"].duplicated()
    log.info("benign: %d in, %d dropped (URL seen in an earlier crawl)", len(b), (~first).sum())
    b, bc = b[first], bc[first]

    for df in (p, b):
        df["url_key"] = _key(df["url"])
        df["domain_key"] = _key(df["identity"])
    p["campaign_key"] = _key(p["source_name"] + ":" + p["campaign"].astype(str))

    names = list(dict.fromkeys([*p["source_name"], *b["source_name"]]))
    src = pd.DataFrame(
        {
            "source_key": np.arange(1, len(names) + 1, dtype="int16"),
            "source_name": names,
            "class_kind": [SOURCES.get(n, ("unknown", "unknown"))[0] for n in names],
            "collection_method": [SOURCES.get(n, ("unknown", "unknown"))[1] for n in names],
        }
    )
    src_key = dict(zip(src["source_name"], src["source_key"], strict=True))

    comps = pd.concat([pc.loc[p.index], bc])
    urls = pd.concat([p[["url_key", "url"]], b[["url_key", "url"]]])
    dim_url = pd.DataFrame(
        {
            "url_key": urls["url_key"].to_numpy(),
            "url_canonical": urls["url"].to_numpy(),
            "scheme": comps["scheme"].to_numpy(),
            "subdomain": comps["subdomain"].to_numpy(),
            "path": comps["path"].to_numpy(),
            "query": comps["query"].to_numpy(),
            "fragment": comps["fragment"].to_numpy(),
            "port": pd.array(comps["port"].to_numpy(), dtype="Int32"),
            "url_length": comps["url_length"].to_numpy(),
        }
    ).drop_duplicates("url_key")

    dom = pd.concat(
        [
            pd.DataFrame(
                {
                    "domain_key": p["domain_key"],
                    "registered_domain": pc["registered_domain"],
                    "tld": pc["tld"],
                    "domain_identity": p["identity"],
                    "is_shared_host": p["is_shared"],
                    "tranco_rank_bucket": None,
                    "benign_group": None,
                }
            ),
            pd.DataFrame(
                {
                    "domain_key": b["domain_key"],
                    "registered_domain": bc["registered_domain"],
                    "tld": bc["tld"],
                    "domain_identity": b["identity"],
                    "is_shared_host": b["is_shared"],
                    "tranco_rank_bucket": b["bucket"],
                    "benign_group": b["benign_group"],
                }
            ),
        ]
    ).drop_duplicates("domain_key")
    dom = dom.assign(creation_date=None, first_cert_date=None, enrichment_status="none")

    camp = (
        p.groupby("campaign_key")
        .agg(n_urls=("url", "size"), earliest_week_key=("week_key", "min"))
        .join(p.groupby("campaign_key")["weeks_spanned"].max())
        .reset_index()
        .assign(family_id=pd.array([None] * p["campaign_key"].nunique(), dtype="Int32"))
    )
    if "family_id" in p.columns and p["family_id"].notna().any():
        # Campaign family = the most common family among its URLs (from step 7's families.parquet).
        top = (
            p.dropna(subset=["family_id"])
            .groupby(["campaign_key", "family_id"])
            .size()
            .rename("n")
            .reset_index()
            .sort_values(["campaign_key", "n", "family_id"])
            .drop_duplicates("campaign_key", keep="last")
            .set_index("campaign_key")["family_id"]
        )
        camp["family_id"] = pd.array(camp["campaign_key"].map(top), dtype="Int32")
        log.info(
            "warehouse: %d of %d campaigns carry a family id",
            camp["family_id"].notna().sum(),
            len(camp),
        )

    def naive(ts: pd.Series) -> pd.Series:
        return pd.to_datetime(ts, utc=True).dt.tz_localize(None)

    fact = pd.concat(
        [
            pd.DataFrame(
                {
                    "url_key": p["url_key"],
                    "domain_key": p["domain_key"],
                    "week_key": p["week_key"].astype("Int32"),
                    "source_key": p["source_name"].map(src_key).astype("int16"),
                    "campaign_key": p["campaign_key"].astype("Int64"),
                    "label": np.int8(1),
                    "first_seen": naive(p["first_seen"]),
                    "last_seen": naive(p["last_seen"]),
                    "n_snapshots": p["n_snapshots"].astype("Int32"),
                    "crawl_id": None,
                }
            ),
            pd.DataFrame(
                {
                    "url_key": b["url_key"],
                    "domain_key": b["domain_key"],
                    "week_key": pd.array([None] * len(b), dtype="Int32"),
                    "source_key": b["source_name"].map(src_key).astype("int16"),
                    "campaign_key": pd.array([None] * len(b), dtype="Int64"),
                    "label": np.int8(0),
                    "first_seen": pd.NaT,
                    "last_seen": pd.NaT,
                    "n_snapshots": pd.array([None] * len(b), dtype="Int32"),
                    "crawl_id": b["crawl_id"],
                }
            ),
        ],
        ignore_index=True,
    )
    fact.insert(0, "obs_id", np.arange(len(fact), dtype="int64"))
    crawls = b[["crawl_id", "crawl_midpoint"]].drop_duplicates()
    weeks = week_blend(cfg, crawls)

    for table, df in (
        ("dim_source", src),
        ("dim_week", weeks),
        ("dim_url", dim_url),
        ("dim_domain", dom),
        ("dim_campaign", camp),
        ("fact_url_observation", fact),
    ):
        con.register("_load", df)
        cols = ", ".join(df.columns)
        con.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM _load")
        con.unregister("_load")
    log.info(
        "warehouse: %d phishing + %d benign observations, %d weeks, %d crawls",
        len(p),
        len(b),
        len(weeks),
        len(crawls),
    )


def week_keys(con) -> pd.Series:
    """All week keys in study order."""
    return con.execute("SELECT week_key FROM dim_week ORDER BY study_week").df()["week_key"]
