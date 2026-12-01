"""Results freeze: checksummed manifests for figures and the demo bundle (design step 16).

A manifest records, for every output file, its sha256 and the sha256 of every result file it was
made from, with the benign provenance and the code commit. A figure is `frozen` only when the
benign data is final; provisional figures are marked so in their title and in the manifest.
"""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from src.log import get_logger

log = get_logger("freeze")
CHUNK = 1 << 20


def sha256(path: str | Path) -> str:
    """Hex sha256 of a file, read in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def git_commit(repo: str | Path) -> str:
    """Current commit of `repo` (with `-dirty` when tracked files have changes), or `unknown`."""
    try:
        head = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return "unknown"
    return head + ("-dirty" if dirty else "")


def manifest(
    outputs: dict[str, list[str | Path]], root: str | Path, prov: dict, commit: str
) -> dict:
    """Manifest for `outputs` ({output path: [input paths]}), paths relative to `root`.

    Every output and input carries its sha256; `frozen` is true only for final benign data.
    """
    root = Path(root)

    def entry(p: str | Path) -> dict:
        p = Path(p)
        return {
            "path": p.relative_to(root).as_posix(),
            "sha256": sha256(p),
            "bytes": p.stat().st_size,
        }

    return {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": commit,
        "benign_status": prov.get("status", "unknown"),
        "benign_source": prov.get("source", "unknown"),
        "frozen": prov.get("status") == "final",
        "files": [
            {**entry(out), "inputs": [entry(i) for i in ins]} for out, ins in outputs.items()
        ],
    }


def write_manifest(m: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(m, indent=2) + "\n")
    log.info("manifest %s: %d files, frozen=%s", path, len(m["files"]), m["frozen"])


def check_manifest(path: str | Path, root: str | Path) -> pd.DataFrame:
    """Re-hash every file in a manifest: one row per file and input, with `ok` (hash matches)."""
    m = json.loads(Path(path).read_text())
    root = Path(root)
    rows = []
    for f in m["files"]:
        for e, role in [(f, "output"), *((i, "input") for i in f["inputs"])]:
            p = root / e["path"]
            rows.append(
                {
                    "path": e["path"],
                    "role": role,
                    "ok": p.exists() and sha256(p) == e["sha256"],
                }
            )
    return pd.DataFrame(rows).drop_duplicates(["path", "role"])
