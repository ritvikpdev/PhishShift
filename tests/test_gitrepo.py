import os
import subprocess

import pandas as pd
import pytest

from src.gitrepo import clone, commits, path_history

IDENT = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]


def _commit(repo, rel, text, when):
    (repo / rel).write_text(text)
    env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    subprocess.run(["git", "-C", str(repo), "add", rel], check=True)
    subprocess.run(["git", *IDENT, "-C", str(repo), "commit", "-q", "-m", rel], check=True, env=env)


@pytest.fixture
def origin(tmp_path):
    repo = tmp_path / "origin"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "uploadpack.allowFilter", "true"], check=True)
    _commit(repo, "feed.txt", "u1\n", "2024-10-12T00:00:00Z")
    _commit(repo, "other.txt", "x\n", "2024-10-12T01:00:00Z")
    _commit(repo, "feed.txt", "u1\nu2\n", "2024-10-12T02:00:00Z")
    return repo


def test_clone_and_commits(origin, tmp_path):
    dest = tmp_path / "clone"
    info = clone(str(origin), dest)
    assert info["cloned"] and info["n_commits"] == 3 and info["git_bytes"] > 0
    df = commits(dest, "feed.txt")
    assert list(df.columns) == ["commit", "committed_at"]
    assert len(df) == 2
    assert list(df["committed_at"]) == [
        pd.Timestamp("2024-10-12T00:00:00Z"),
        pd.Timestamp("2024-10-12T02:00:00Z"),
    ]
    assert df["committed_at"].is_monotonic_increasing


def test_existing_clone_is_reused(origin, tmp_path):
    dest = tmp_path / "clone"
    first = clone(str(origin), dest)
    again = clone(str(origin), dest)
    assert not again["cloned"] and again["head"] == first["head"]


def test_wrong_origin_or_dirty_dest_raises(origin, tmp_path):
    dest = tmp_path / "clone"
    clone(str(origin), dest)
    with pytest.raises(ValueError):
        clone("https://example.invalid/other.git", dest)
    junk = tmp_path / "junk"
    junk.mkdir()
    (junk / "file").write_text("x")
    with pytest.raises(FileExistsError):
        clone(str(origin), junk)


def test_blobless_clone_has_history_but_no_checkout(origin, tmp_path):
    dest = tmp_path / "blobless"
    info = clone(f"file://{origin}", dest, blobless=True)
    assert info["blobless"] and info["n_commits"] == 3
    assert len(commits(dest, "feed.txt")) == 2
    assert not (dest / "feed.txt").exists()


def test_path_history_one_row_per_commit_and_path(origin, tmp_path):
    dest = tmp_path / "clone"
    clone(f"file://{origin}", dest, blobless=True)
    df = path_history(dest, [":(glob)*.txt"])
    assert list(df.columns) == ["commit", "committed_at", "path"]
    assert list(df["path"]) == ["feed.txt", "other.txt", "feed.txt"]
    assert df["committed_at"].is_monotonic_increasing
    assert path_history(dest, ["nothing-here"]).empty


def test_no_commits_for_unknown_path(origin, tmp_path):
    dest = tmp_path / "clone"
    clone(str(origin), dest)
    assert commits(dest, "missing.txt").empty
