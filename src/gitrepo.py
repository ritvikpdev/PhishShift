"""Clone source repositories and list commits that touched a file (git binary, no web API)."""

import subprocess
from pathlib import Path

import pandas as pd

from src.log import get_logger

log = get_logger("gitrepo")


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], check=True, capture_output=True, text=True)
    return result.stdout


def _dir_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def clone(url: str, dest: str | Path, blobless: bool = False) -> dict:
    """Clone `url` into `dest`, or reuse an existing clone of the same URL (resumable, no refetch).

    Returns url, dest, head, n_commits, git_bytes, blobless, cloned (False when reused).
    """
    dest = Path(dest)
    if (dest / ".git").exists():
        origin = _git("-C", str(dest), "remote", "get-url", "origin").strip()
        if origin != url:
            raise ValueError(f"{dest} is a clone of {origin!r}, not {url!r}")
        cloned = False
        log.info("reusing clone at %s", dest)
    else:
        if dest.exists() and any(dest.iterdir()):
            raise FileExistsError(f"{dest} exists, is not empty and is not a git clone")
        args = ["clone", "--quiet", *(["--filter=blob:none"] if blobless else []), url, str(dest)]
        _git(*args)
        cloned = True
    info = {
        "url": url,
        "dest": str(dest),
        "head": _git("-C", str(dest), "rev-parse", "HEAD").strip(),
        "n_commits": int(_git("-C", str(dest), "rev-list", "--count", "HEAD")),
        "git_bytes": _dir_bytes(dest / ".git"),
        "blobless": blobless,
        "cloned": cloned,
    }
    log.info("%s: %d commits, %d bytes in .git", dest.name, info["n_commits"], info["git_bytes"])
    return info


def commits(repo: str | Path, path: str) -> pd.DataFrame:
    """Commits that touched `path`, oldest first: columns `commit`, `committed_at` (UTC)."""
    out = _git("-C", str(repo), "log", "--reverse", "--format=%H%x09%ct", "--", path)
    rows = [line.split("\t") for line in out.splitlines() if line]
    df = pd.DataFrame(rows, columns=["commit", "committed_at"])
    df["committed_at"] = pd.to_datetime(df["committed_at"].astype("int64"), unit="s", utc=True)
    log.info("%s: %d commits touch %s", Path(repo).name, len(df), path)
    return df
