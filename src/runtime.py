"""Wall time and peak memory per build step, appended to reports/runtime.csv."""

import csv
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from src.log import get_logger

COLUMNS = ["step", "started_at_utc", "wall_sec", "peak_rss_mb", "status"]
log = get_logger("runtime")


def peak_rss_mb() -> float:
    """Peak resident memory of this process so far (ru_maxrss is bytes on macOS, KiB on Linux;
    NaN on Windows, which has no `resource` module)."""
    try:
        import resource
    except ImportError:
        return float("nan")
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    scale = 1 if sys.platform == "darwin" else 1024
    return peak * scale / 2**20


@contextmanager
def track(step: str, csv_path: str | Path) -> Iterator[None]:
    """Time a block and append one row. Peak RSS is process-wide, so run one step per process."""
    started = datetime.now(UTC).isoformat(timespec="seconds")
    t0 = time.perf_counter()
    status = "ok"
    try:
        yield
    except BaseException:
        status = "error"
        raise
    finally:
        row = {
            "step": step,
            "started_at_utc": started,
            "wall_sec": round(time.perf_counter() - t0, 3),
            "peak_rss_mb": round(peak_rss_mb(), 1),
            "status": status,
        }
        csv_path = Path(csv_path)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        is_new = not csv_path.exists()
        with csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            if is_new:
                writer.writeheader()
            writer.writerow(row)
        log.info(
            "step %s %s in %.1fs, peak %.0f MB", step, status, row["wall_sec"], row["peak_rss_mb"]
        )
