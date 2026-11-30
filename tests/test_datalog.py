import csv
import hashlib

import pytest

from src.datalog import COLUMNS, log_file


def _rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def test_logs_once_and_returns_sha(tmp_path):
    f = tmp_path / "feed.txt"
    f.write_bytes(b"a\nb\n")
    log_csv = tmp_path / "raw" / "data_log.csv"
    digest = log_file(f, "https://example.org/feed", 2, log_csv)
    assert digest == hashlib.sha256(b"a\nb\n").hexdigest()
    assert log_file(f, "https://example.org/feed", 2, log_csv) == digest  # idempotent
    rows = _rows(log_csv)
    assert len(rows) == 1
    assert list(rows[0]) == COLUMNS
    assert rows[0]["rows"] == "2" and rows[0]["size_bytes"] == "4"


def test_rows_may_be_unknown(tmp_path):
    f = tmp_path / "blob.bin"
    f.write_bytes(b"\x00\x01")
    log_csv = tmp_path / "data_log.csv"
    log_file(f, "src", None, log_csv)
    assert _rows(log_csv)[0]["rows"] == ""


def test_changed_content_under_same_name_raises(tmp_path):
    f = tmp_path / "feed.txt"
    log_csv = tmp_path / "data_log.csv"
    f.write_bytes(b"v1")
    log_file(f, "src", 1, log_csv)
    f.write_bytes(b"v2")
    with pytest.raises(ValueError, match="immutable"):
        log_file(f, "src", 1, log_csv)
    assert len(_rows(log_csv)) == 1


def test_same_content_new_name_is_a_new_row(tmp_path):
    log_csv = tmp_path / "data_log.csv"
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_bytes(b"same")
        log_file(tmp_path / name, "src", 1, log_csv)
    assert [r["file_name"] for r in _rows(log_csv)] == ["a.txt", "b.txt"]


def test_same_name_in_different_folders_are_different_files(tmp_path):
    log_csv = tmp_path / "raw" / "data_log.csv"
    for crawl, body in (("CC-A", b"index a"), ("CC-B", b"index b")):
        f = tmp_path / "raw" / "commoncrawl" / crawl / "cluster.idx"
        f.parent.mkdir(parents=True)
        f.write_bytes(body)
        log_file(f, f"https://example.org/{crawl}", 1, log_csv)
    keys = [r["file_name"] for r in _rows(log_csv)]
    assert keys == ["commoncrawl/CC-A/cluster.idx", "commoncrawl/CC-B/cluster.idx"]
    changed = tmp_path / "raw" / "commoncrawl" / "CC-A" / "cluster.idx"
    changed.write_bytes(b"different")
    with pytest.raises(ValueError, match="immutable"):
        log_file(changed, "src", 1, log_csv)


def test_rows_with_bare_names_still_match_by_stored_path(tmp_path):
    raw = tmp_path / "raw"
    f = raw / "sub" / "x.csv"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"v1")
    log_csv = raw / "data_log.csv"
    log_file(f, "src", 1, log_csv)
    legacy = log_csv.read_text().replace("sub/x.csv,", "x.csv,")  # as written by the old key
    log_csv.write_text(legacy)
    log_file(f, "src", 1, log_csv)  # same content: still a no-op
    assert len(_rows(log_csv)) == 1
