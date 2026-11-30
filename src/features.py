"""URL features (design 4.1, 4.2): engineered columns, text vectorizers, transactions."""

import re

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer, TfidfVectorizer

from src.log import get_logger

log = get_logger("features")

_URL_RE = (
    r"^(?P<scheme>[A-Za-z][A-Za-z0-9+.\-]*)://(?:(?P<userinfo>[^@/?#]*)@)?"
    r"(?P<host>\[[^\]]*\]|[^:/?#]*)(?::(?P<port>\d+))?(?P<path>[^?#]*)"
    r"(?:\?(?P<query>[^#]*))?(?:#(?P<fragment>.*))?$"
)
_TOKEN_SPLIT = re.compile(r"[/.\-_?=&:]+")
_IPV4 = r"^\d{1,3}(?:\.\d{1,3}){3}$"
#: The design's 29 engineered columns (design 4.1).
ENGINEERED = [
    "url_len",
    "host_len",
    "path_len",
    "query_len",
    "n_subdomains",
    "path_depth",
    "n_params",
    "digit_ratio",
    "letter_ratio",
    "n_dash",
    "n_underscore",
    "n_at",
    "n_equals",
    "n_percent",
    "n_tilde",
    "n_dot",
    "is_ip",
    "is_punycode",
    "has_port",
    "is_https",
    "n_keywords",
    "tld_freq",
    "longest_digit_run",
    "n_tokens",
    "mean_token_len",
    "entropy_url",
    "entropy_host",
    "entropy_path",
    "is_shared_host",
]


def split_url(urls: pd.Series) -> pd.DataFrame:
    """Vectorised URL parts: scheme, userinfo, host, port, path, query, fragment, tld."""
    parts = urls.str.extract(_URL_RE).fillna("")
    parts["tld"] = (
        parts["host"]
        .str.rsplit(".", n=1)
        .str[-1]
        .where(parts["host"].str.contains(".", regex=False), "")
    )
    return parts


def fit_bins(ref: pd.DataFrame) -> dict:
    """Bins fitted on a reference window: URL length and entropy tertiles, TLD frequencies."""
    parts = split_url(ref["url"])
    lengths = ref["url"].str.len()
    entropy = pd.Series(shannon_entropy(ref["url"]))
    return {
        "len_tertiles": lengths.quantile([1 / 3, 2 / 3]).tolist(),
        "entropy_tertiles": entropy.quantile([1 / 3, 2 / 3]).tolist(),
        "tld_freq": parts["tld"].value_counts(normalize=True).to_dict(),
    }


def shannon_entropy(text: pd.Series) -> np.ndarray:
    """Shannon entropy (bits) of each string's byte distribution, vectorised via a sparse count
    matrix (strings x 256 byte values)."""
    raw = [t.encode("utf-8", "replace") for t in text]
    lengths = np.fromiter((len(b) for b in raw), dtype=np.int64, count=len(raw))
    codes = np.frombuffer(b"".join(raw), dtype=np.uint8)
    rows = np.repeat(np.arange(len(raw)), lengths)
    counts = sparse.csr_matrix(
        (np.ones(len(codes)), (rows, codes)), shape=(len(raw), 256)
    )  # duplicates are summed
    counts.sum_duplicates()
    p = counts.data / np.repeat(np.maximum(lengths, 1), np.diff(counts.indptr))
    out = np.zeros(len(raw))
    np.add.at(out, np.repeat(np.arange(len(raw)), np.diff(counts.indptr)), -p * np.log2(p))
    return out


def engineered(
    df: pd.DataFrame,
    bins: dict,
    keywords: list[str] | None = None,
    shared_hosts: list[str] | None = None,
) -> pd.DataFrame:
    """The 29 engineered URL features (unscaled). Uses only the URL text: never source columns."""
    url = df["url"].reset_index(drop=True)  # positional index; restored at the end
    p = split_url(url)
    n = url.str.len().replace(0, 1)
    kw = keywords or []
    lower = url.str.lower()
    tokens = lower.str.split(r"[/.\-_?=&:]+", regex=True).explode()
    tokens = tokens[tokens.str.len() > 0]
    shared = np.zeros(len(url), dtype=bool)
    for h in shared_hosts or []:
        shared |= (p["host"].eq(h) | p["host"].str.endswith("." + h)).to_numpy()
    out = pd.DataFrame(
        {
            "url_len": url.str.len(),
            "host_len": p["host"].str.len(),
            "path_len": p["path"].str.len(),
            "query_len": p["query"].str.len(),
            "n_subdomains": p["host"].str.count(r"\.").sub(1).clip(lower=0),
            "path_depth": p["path"].str.count("/"),
            "n_params": p["query"].str.count("&").add(p["query"].ne("")),
            "digit_ratio": url.str.count(r"\d") / n,
            "letter_ratio": url.str.count(r"[A-Za-z]") / n,
            "n_dash": url.str.count("-"),
            "n_underscore": url.str.count("_"),
            "n_at": url.str.count("@"),
            "n_equals": url.str.count("="),
            "n_percent": url.str.count("%"),
            "n_tilde": url.str.count("~"),
            "n_dot": url.str.count(r"\."),
            "is_ip": p["host"].str.match(_IPV4),
            "is_punycode": p["host"].str.contains("xn--", regex=False),
            "has_port": p["port"].ne(""),
            "is_https": p["scheme"].str.lower().eq("https"),
            "n_keywords": sum(lower.str.count(re.escape(k)) for k in kw) if kw else 0,
            "tld_freq": p["tld"].map(bins["tld_freq"]).fillna(0.0),
            "longest_digit_run": url.str.extractall(r"(\d+)")[0]
            .str.len()
            .groupby(level=0)
            .max()
            .reindex(range(len(url)), fill_value=0)
            .to_numpy(),
            "n_tokens": tokens.groupby(level=0)
            .size()
            .reindex(range(len(url)), fill_value=0)
            .to_numpy(),
            "mean_token_len": tokens.str.len()
            .groupby(level=0)
            .mean()
            .reindex(range(len(url)), fill_value=0)
            .to_numpy(),
            "entropy_url": shannon_entropy(url),
            "entropy_host": shannon_entropy(p["host"]),
            "entropy_path": shannon_entropy(p["path"]),
            "is_shared_host": shared,
        },
    )
    out.index = df.index
    return out[ENGINEERED].astype(float)


def url_tokens(url: str) -> list[str]:
    """Tokens split on / . - _ ? = & :"""
    return [t for t in _TOKEN_SPLIT.split(url.lower()) if t]


class UrlVectorizer:
    """Token TF-IDF + char n-gram TF-IDF, refit at every retrain (CSR output)."""

    def __init__(self, cfg_features: dict) -> None:
        f = cfg_features
        self.char = TfidfVectorizer(
            analyzer="char",
            ngram_range=tuple(f["char_ngrams"]),
            min_df=f["char_min_df"],
            max_features=f["char_max_features"],
            lowercase=False,
            dtype=np.float32,
        )
        self.tok = TfidfVectorizer(
            tokenizer=url_tokens,
            token_pattern=None,
            lowercase=False,
            min_df=f["token_min_df"],
            stop_words=list(f["url_stopwords"]),
            dtype=np.float32,
        )
        self.use_tokens = True

    def fit(self, urls: pd.Series) -> UrlVectorizer:
        """Fit both vocabularies on training URLs."""
        self.char.fit(urls)
        try:
            self.tok.fit(urls)
        except ValueError:  # no token reaches min_df (tiny data)
            self.use_tokens = False
            log.warning("token vocabulary empty at min_df; using char n-grams only")
        return self

    def transform(self, urls: pd.Series) -> sparse.csr_matrix:
        """CSR matrix: char block, then token block."""
        blocks = [self.char.transform(urls)]
        if self.use_tokens:
            blocks.append(self.tok.transform(urls))
        return sparse.hstack(blocks, format="csr")


class HashedNgrams:
    """Hashed char n-gram counts (no sign flip), optionally with IDF from a reference window."""

    def __init__(self, n_features: int, ngram_range: tuple[int, int], use_idf: bool) -> None:
        self.hasher = HashingVectorizer(
            analyzer="char",
            ngram_range=tuple(ngram_range),
            n_features=n_features,
            alternate_sign=False,
            norm=None,
            lowercase=False,
            dtype=np.float32,
        )
        self.idf = TfidfTransformer() if use_idf else None

    def fit(self, urls: pd.Series) -> HashedNgrams:
        """Fit the IDF (if any) on reference URLs; hashing itself needs no fit."""
        if self.idf is not None:
            self.idf.fit(self.hasher.transform(urls))
        return self

    def transform(self, urls: pd.Series) -> sparse.csr_matrix:
        """Counts (or TF-IDF) as CSR; unseen n-grams still land in a hashed column."""
        x = self.hasher.transform(urls)
        return self.idf.transform(x) if self.idf is not None else x


def token_vocab(urls: pd.Series, min_count: int) -> dict[str, set[str]]:
    """Host and path tokens appearing in at least `min_count` URLs (fit on training URLs)."""
    p = split_url(urls)
    vocab = {}
    for part in ("host", "path"):
        tokens = p[part].map(lambda s: set(url_tokens(s))).explode().dropna()
        counts = tokens.value_counts()
        vocab[part] = set(counts[counts >= min_count].index)
    return vocab


def transactions(
    df: pd.DataFrame,
    bins: dict,
    vocab: dict[str, set[str]],
    keywords: list[str] = (),
    shared_hosts: list[str] = (),
) -> list[frozenset]:
    """Item sets per URL (design 4.2): TLD, LEN and ENTROPY tertiles, SUBDOMAINS, HAS_QUERY,
    HAS_IP, SHARED_HOST, KW (sensitive keywords), HOST_TOK and PATH_TOK (vocabulary tokens)."""
    p = split_url(df["url"])
    lo, hi = bins["len_tertiles"]
    length = df["url"].str.len()
    len_item = np.select([length <= lo, length <= hi], ["LEN=short", "LEN=mid"], "LEN=long")
    e_lo, e_hi = bins.get("entropy_tertiles", (np.inf, np.inf))
    ent = shannon_entropy(df["url"])
    ent_item = np.select([ent <= e_lo, ent <= e_hi], ["ENTROPY=low", "ENTROPY=mid"], "ENTROPY=high")
    shared = np.zeros(len(df), dtype=bool)
    for h in shared_hosts:
        shared |= (p["host"].eq(h) | p["host"].str.endswith("." + h)).to_numpy()
    lower = df["url"].str.lower()
    kw_items = [np.where(lower.str.contains(k, regex=False), f"KW={k}", "") for k in keywords]
    subs = p["host"].str.count(r"\.").sub(1).clip(lower=0, upper=3)
    sub_item = "SUBDOMAINS=" + subs.astype(str).str.replace("3", "3+")
    base = pd.DataFrame(
        {
            "tld": "TLD=" + p["tld"],
            "len": len_item,
            "sub": sub_item,
            "query": np.where(p["query"].ne(""), "HAS_QUERY", ""),
            "ip": np.where(p["host"].str.match(_IPV4), "HAS_IP", ""),
            "entropy": ent_item,
            "shared": np.where(shared, "SHARED_HOST", ""),
            **{f"kw{i}": col for i, col in enumerate(kw_items)},
        },
        index=df.index,
    )
    host_tok = p["host"].map(
        lambda s: {f"HOST_TOK={t}" for t in url_tokens(s) if t in vocab["host"]}
    )
    path_tok = p["path"].map(
        lambda s: {f"PATH_TOK={t}" for t in url_tokens(s) if t in vocab["path"]}
    )
    rows = base.to_numpy().tolist()
    return [
        frozenset(i for i in r if i) | h | t
        for r, h, t in zip(rows, host_tok, path_tok, strict=True)
    ]
