import csv

import pytest

from src.runtime import COLUMNS, peak_rss_mb, track


def _rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def test_track_appends_rows(tmp_path):
    out = tmp_path / "reports" / "runtime.csv"
    with track("a", out):
        pass
    with pytest.raises(RuntimeError), track("b", out):
        raise RuntimeError("boom")
    rows = _rows(out)
    assert list(rows[0]) == COLUMNS
    assert [(r["step"], r["status"]) for r in rows] == [("a", "ok"), ("b", "error")]
    assert float(rows[0]["wall_sec"]) >= 0
    assert float(rows[0]["peak_rss_mb"]) > 0


def test_peak_rss_is_plausible():
    assert 1 < peak_rss_mb() < 100_000
