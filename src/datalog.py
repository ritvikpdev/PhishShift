"""Provenance log for downloaded raw files, keyed by file name + sha256."""

import csv
import hashlib
from datetime import UTC, datetime
from pathlib import Path

from src.log import get_logger

COLUMNS = ["file_name", "sha256", "size_bytes", "rows", "source_url", "logged_at_utc", "path"]
_HASH_CHUNK = 1 << 20
log = get_logger("datalog")


def sha256_file(path: str | Path) -> str:
    """Stream a file through sha256."""
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk := f.read(_HASH_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def _read_log(log_csv: Path) -> list[dict[str, str]]:
    if not log_csv.exists():
        return []
    with log_csv.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def log_file(path: str | Path, source_url: str, rows: int | None, log_csv: str | Path) -> str:
    """Record a downloaded file and return its sha256.

    Logging the same (name, sha256) twice is a no-op. The same name with a different sha256 raises,
    because files in data/raw are immutable: save new content under a new name.
    """
    path, log_csv = Path(path), Path(log_csv)
    digest = sha256_file(path)
    same_name = [r for r in _read_log(log_csv) if r["file_name"] == path.name]
    if any(r["sha256"] == digest for r in same_name):
        log.debug("already logged: %s %s", path.name, digest[:12])
        return digest
    if same_name:
        raise ValueError(
            f"{path.name} is already logged with sha256 {same_name[0]['sha256'][:12]}..., "
            f"now {digest[:12]}...; data/raw is immutable, save new content under a new name"
        )
    row = {
        "file_name": path.name,
        "sha256": digest,
        "size_bytes": path.stat().st_size,
        "rows": "" if rows is None else int(rows),
        "source_url": source_url,
        "logged_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "path": str(path),
    }
    log_csv.parent.mkdir(parents=True, exist_ok=True)
    is_new = not log_csv.exists()
    with log_csv.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)
    log.info("logged %s (%d bytes, rows=%s) %s", path.name, row["size_bytes"], rows, digest[:12])
    return digest
