"""Phishing timelines from feed git history (design 2.2): snapshots, first/last seen, weeks."""

import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from src.gitrepo import commits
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


def iter_blobs(repo: str | Path, specs: list[str]) -> Iterator[bytes | None]:
    """Contents of `rev:path` specs, one at a time, from one `git cat-file --batch` process.

    Yields None for a missing spec (for example a path deleted in that commit). Streams, so memory
    holds one blob at a time.
    """
    proc = subprocess.Popen(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )

    def feed() -> None:
        proc.stdin.write(("\n".join(specs) + "\n").encode())
        proc.stdin.close()

    writer = threading.Thread(target=feed, daemon=True)
    writer.start()
    for _ in specs:
        header = proc.stdout.readline().split()
        if not header or header[-1] in (b"missing", b"ambiguous"):
            yield None
            continue
        blob = proc.stdout.read(int(header[2]))
        proc.stdout.read(1)  # trailing newline after the content
        yield blob
    writer.join()
    proc.stdout.close()
    if proc.wait() != 0:
        raise RuntimeError(f"git cat-file failed in {repo}")


def _timeline(repo: str | Path, specs: list[str], times: pd.Series) -> pd.DataFrame:
    """url_raw, first_seen, last_seen, n_snapshots over the blobs of `specs` seen at `times`."""
    lines, stamps = [], []
    for blob, ts in zip(iter_blobs(repo, specs), times, strict=True):
        if blob is None:
            continue
        rows = blob.decode("utf-8", "replace").split()
        lines.extend(rows)
        stamps.append(np.full(len(rows), ts.value, dtype="int64"))
    long = pd.DataFrame(
        {
            "url_raw": pd.Series(lines, dtype=str),
            "seen": pd.to_datetime(np.concatenate(stamps) if stamps else [], utc=True),
        }
    )
    out = (
        long.groupby("url_raw", sort=False)["seen"]
        .agg(first_seen="min", last_seen="max", n_snapshots="size")
        .reset_index()
    )
    log.info("timeline: %d blobs, %d lines, %d distinct URLs", len(specs), len(long), len(out))
    return out


def build_timeline(repo: str | Path, path: str, snapshots: pd.DataFrame) -> pd.DataFrame:
    """Per raw URL across `snapshots` of one file: url_raw, first_seen, last_seen, n_snapshots."""
    specs = [f"{c}:{path}" for c in snapshots["commit"]]
    return _timeline(repo, specs, snapshots["committed_at"])


def build_file_timeline(repo: str | Path, history: pd.DataFrame) -> pd.DataFrame:
    """Like `build_timeline` over (commit, committed_at, path) rows, for feeds split over files."""
    specs = (history["commit"] + ":" + history["path"]).tolist()
    return _timeline(repo, specs, history["committed_at"])


def snapshot_sizes(repo: str | Path, path: str) -> pd.DataFrame:
    """URLs per snapshot for every commit of `path`: commit, committed_at, n_urls (streamed)."""
    c = commits(repo, path)
    sizes = [
        0 if blob is None else len(blob.split())
        for blob in iter_blobs(repo, [f"{x}:{path}" for x in c["commit"]])
    ]
    return c.assign(n_urls=sizes)


def detect_cap_change(sizes: pd.DataFrame, window_days: int) -> pd.Timestamp | None:
    """Day the snapshot cap dropped, or None.

    The cap is the typical daily maximum snapshot size. Compares the median daily maximum of the
    first and last `window_days` days; if the cap fell, returns the day after the last day whose
    maximum is above the midpoint between the two caps.
    """
    daily = sizes.set_index("committed_at")["n_urls"].resample("D").max().dropna()
    if len(daily) < 2 * window_days:
        return None
    before = daily.iloc[:window_days].median()
    after = daily.iloc[-window_days:].median()
    if after >= before:
        return None
    mid = (before + after) / 2
    last_high = daily[daily > mid].index.max()
    return last_high + pd.Timedelta(days=1)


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


def snapshot_coverage(snapshots: pd.DataFrame, hours_utc: list[int]) -> pd.DataFrame:
    """Kept snapshots per ISO week vs the expected 7 x len(hours_utc): week_key, kept, empty."""
    kept = assign_week(snapshots["slot"]).value_counts().sort_index()
    out = kept.rename("kept").rename_axis("week_key").reset_index()
    out["empty"] = 7 * len(hours_utc) - out["kept"]
    return out


def usable_weeks(counts: pd.Series, min_urls: int, max_factor: float) -> pd.Series:
    """True for weeks with at least `min_urls` URLs and at most `max_factor` x the median week
    (larger weeks are backlog dumps, not new links)."""
    return (counts >= min_urls) & (counts <= max_factor * counts.median())
