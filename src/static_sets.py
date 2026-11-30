"""Static benign/phishing sets (HuggingFace, UCI) for sensitivity runs: load, label check.

Label meaning is decided by the data, not by documentation alone: the label whose URLs sit on
known phishing domains (OpenPhish, outside shared-hosting platforms) is phishing. Stored with
1 = phishing.
"""

import io
import zipfile

import pandas as pd

from src import benign
from src.config import repo_path
from src.features import split_url
from src.log import get_logger
from src.url_parser import _EXTRACT, canonicalize

log = get_logger("static_sets")
SETS = {
    "huggingface": ("hf_benign_csv", "huggingface/PhishBenignDataset.csv", "url", "label"),
    "uci": ("uci_zip", "uci/phiusiil_dataset_967.zip", "URL", "label"),
}


def load_static_set(name: str, cfg: dict) -> pd.DataFrame:
    """Raw rows of a downloaded static set: url (scheme added when missing), label_raw."""
    _, rel, url_col, label_col = SETS[name]
    path = benign.raw_dir(cfg, *rel.split("/"))
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            member = next(m for m in z.namelist() if m.lower().endswith(".csv"))
            df = pd.read_csv(io.BytesIO(z.read(member)), usecols=[url_col, label_col])
    else:
        df = pd.read_csv(path, usecols=[url_col, label_col])
    url = df[url_col].astype(str).str.strip()
    no_scheme = ~url.str.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://")
    log.info("%s: %d rows, %d without a scheme (http:// added)", name, len(df), no_scheme.sum())
    url = url.where(~no_scheme, "http://" + url)
    return pd.DataFrame(
        {"url": url, "label_raw": df[label_col].to_numpy(), "had_scheme": ~no_scheme}
    )


def registered_domains(urls: pd.Series) -> pd.Series:
    """Registered domain per URL (offline suffix list), computed once per distinct host."""
    hosts = split_url(urls)["host"].str.lower()
    uniq = pd.Series(hosts.unique())
    reg = uniq.map(lambda h: _EXTRACT(h).top_domain_under_public_suffix or h)
    return hosts.map(dict(zip(uniq, reg, strict=True)))


def label_check(
    df: pd.DataFrame, tranco: pd.DataFrame, top: int, known_phish: set[str], platforms: set[str]
) -> pd.DataFrame:
    """Per raw label: rows; share of URLs on Tranco's top `top` and top 1M; and the deciding
    signal, the share whose registered domain is a known phishing domain (`known_phish`, e.g. from
    OpenPhish). Registered domains in `platforms` (shared hosting) are excluded from that share:
    phishing hosted on popular platforms would otherwise look legitimate."""
    dom = registered_domains(df["url"])
    on_platform = dom.isin(platforms)
    frame = pd.DataFrame(
        {
            "label_raw": df["label_raw"].to_numpy(),
            "on_platform": on_platform.to_numpy(),
            "top_share": dom.isin(set(tranco.loc[tranco["rank"] <= top, "domain"])).to_numpy(),
            "tranco_share": dom.isin(set(tranco["domain"])).to_numpy(),
            "known_phish": (dom.isin(known_phish) & ~on_platform).to_numpy(),
        }
    )
    out = frame.groupby("label_raw").agg(
        rows=("top_share", "size"),
        on_platform=("on_platform", "mean"),
        top_share=("top_share", "mean"),
        tranco_share=("tranco_share", "mean"),
        known_phish_share=("known_phish", "mean"),
    )
    return out.reset_index()


def phishing_value(check: pd.DataFrame) -> object:
    """The raw label value meaning phishing: the one most often on known phishing domains."""
    return check.loc[check["known_phish_share"].idxmax(), "label_raw"]


def normalise(df: pd.DataFrame, phish_value: object) -> pd.DataFrame:
    """Canonical URL and label with 1 = phishing; unparsable URLs dropped, duplicates merged."""
    out = pd.DataFrame(
        {
            "url": df["url"].map(canonicalize),
            "label": (df["label_raw"] == phish_value).astype("int8"),
            "had_scheme": df["had_scheme"],
        }
    )
    bad = out["url"].isna()
    log.info("normalise: %d in, %d dropped (unparsable)", len(out), bad.sum())
    out = out[~bad]
    conflict = out.groupby("url")["label"].transform("nunique") > 1
    log.info("normalise: %d rows, %d dropped (same URL with both labels)", len(out), conflict.sum())
    out = out[~conflict].drop_duplicates("url")
    log.info("normalise: %d unique URLs kept", len(out))
    return out.reset_index(drop=True)


def save_static_set(name: str, df: pd.DataFrame, cfg: dict) -> None:
    """Write the normalised set to data/interim/static/<name>.parquet."""
    out = repo_path(cfg["paths"]["interim"]) / "static"
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / f"{name}.parquet", index=False)
