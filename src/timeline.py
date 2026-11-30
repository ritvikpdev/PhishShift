"""Phishing timelines from feed git history (design 2.2): snapshots, first/last seen, weeks."""

import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from src.log import get_logger

log = get_logger("timeline")


def select_snapshots(
    commits: pd.DataFrame, hours_utc: list[int], tolerance_min: int
) -> pd.DataFrame:
    """The commit nearest each daily `hours_utc` mark (UTC), within `tolerance_min` minutes.

    Harmonises feeds whose publishing cadence changes. Input columns `commit`, `committed_at`;
    output adds `slot`. Empty slots are logged.
    """
    if commits.empty:
        return commits.assign(slot=pd.Series(dtype="datetime64[ns, UTC]"))
    c = commits.sort_values("committed_at").reset_index(drop=True)
    days = pd.date_range(
        c["committed_at"].min().floor("D"), c["committed_at"].max().ceil("D"), freq="D"
    )
    slots = (
        pd.DataFrame({"slot": [d + pd.Timedelta(hours=h) for d in days for h in hours_utc]})
        .sort_values("slot")
        .reset_index(drop=True)
    )
    slots = slots[
        slots["slot"].between(
            c["committed_at"].min() - pd.Timedelta(minutes=tolerance_min),
            c["committed_at"].max() + pd.Timedelta(minutes=tolerance_min),
        )
    ]
    picked = pd.merge_asof(
        slots,
        c,
        left_on="slot",
        right_on="committed_at",
        direction="nearest",
        tolerance=pd.Timedelta(minutes=tolerance_min),
    )
    empty = picked["commit"].isna()
    log.info(
        "snapshots: %d commits in, %d slots, %d kept, %d empty slots",
        len(c),
        len(picked),
        (~empty).sum(),
        empty.sum(),
    )
    return picked[~empty][["commit", "committed_at", "slot"]].reset_index(drop=True)


def _read_blobs(repo: str | Path, specs: list[str]) -> list[bytes | None]:
    """Contents of `rev:path` specs through one `git cat-file --batch` process (None if missing)."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        input=("\n".join(specs) + "\n").encode(),
        capture_output=True,
        check=True,
    )
    out, pos, blobs = proc.stdout, 0, []
    for _ in specs:
        end = out.index(b"\n", pos)
        header = out[pos:end].split()
        pos = end + 1
        if header[-1] == b"missing":
            blobs.append(None)
            continue
        size = int(header[2])
        blobs.append(out[pos : pos + size])
        pos += size + 1  # content is followed by a newline
    return blobs


def build_timeline(repo: str | Path, path: str, snapshots: pd.DataFrame) -> pd.DataFrame:
    """Per raw URL line across `snapshots`: url_raw, first_seen, last_seen, n_snapshots."""
    blobs = _read_blobs(repo, [f"{c}:{path}" for c in snapshots["commit"]])
    lines, times = [], []
    for blob, ts in zip(blobs, snapshots["committed_at"], strict=True):
        if blob is None:
            continue
        rows = [x.strip() for x in blob.decode("utf-8", "replace").splitlines()]
        rows = [x for x in rows if x]
        lines.extend(rows)
        times.append(np.full(len(rows), ts.value, dtype="int64"))
    long = pd.DataFrame(
        {
            "url_raw": pd.Series(lines, dtype=str),
            "seen": pd.to_datetime(np.concatenate(times) if times else [], utc=True),
        }
    )
    out = (
        long.groupby("url_raw", sort=False)["seen"]
        .agg(first_seen="min", last_seen="max", n_snapshots="size")
        .reset_index()
    )
    log.info("timeline: %d snapshots, %d lines, %d distinct URLs", len(blobs), len(long), len(out))
    return out


def snapshot_sizes(repo: str | Path, path: str) -> pd.DataFrame:
    """URLs per snapshot for every commit of `path` (cap-change detection). Built in step 3."""
    raise NotImplementedError("design step 3")


def detect_cap_change(sizes: pd.DataFrame) -> pd.Timestamp | None:
    """Date the feed's snapshot cap changed (500 -> 300). Built in step 3."""
    raise NotImplementedError("design step 3")


def assign_week(ts: pd.Series) -> pd.Series:
    """ISO week key (year * 100 + week; weeks start Monday, UTC) for each timestamp."""
    iso = pd.to_datetime(ts, utc=True).dt.isocalendar()
    return (iso["year"].astype("int64") * 100 + iso["week"].astype("int64")).rename("week_key")


def week_start(week_key: pd.Series) -> pd.Series:
    """Monday (UTC date) of each ISO week key."""
    keys = pd.Series(week_key).astype("int64")
    text = (keys // 100).astype(str) + "-W" + (keys % 100).astype(str).str.zfill(2) + "-1"
    return pd.to_datetime(text, format="%G-W%V-%u").dt.date


def weekly_subsample(df: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    """At most `n` rows per `week_key`, chosen at random with `seed`."""
    rng = np.random.default_rng(seed)
    order = df.assign(_r=rng.random(len(df))).sort_values(["week_key", "_r"])
    out = order.groupby("week_key", sort=False).head(n).drop(columns="_r")
    log.info("weekly subsample: %d rows in, %d kept (n=%d per week)", len(df), len(out), n)
    return out
