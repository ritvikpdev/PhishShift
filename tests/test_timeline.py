import pandas as pd

from src import timeline
from src.gitrepo import commits
from tests.synth import feed_repo


def test_select_snapshots_keeps_nearest_commit_per_slot():
    t = pd.to_datetime(
        [
            "2025-01-01T00:02Z",
            "2025-01-01T00:20Z",
            "2025-01-01T05:00Z",
            "2025-01-01T11:30Z",
            "2025-01-02T00:00Z",
            "2025-01-02T14:30Z",
        ]
    )
    c = pd.DataFrame({"commit": list("abcdef"), "committed_at": t})
    out = timeline.select_snapshots(c, [0, 12], tolerance_min=60)
    # 01-01 00:00 -> a, 01-01 12:00 -> d (30 min), 01-02 00:00 -> e, 01-02 12:00 empty (150 min)
    assert list(out["commit"]) == ["a", "d", "e"]
    assert out["slot"].dt.hour.tolist() == [0, 12, 0]


def test_build_timeline_first_last_seen(tmp_path):
    repo = feed_repo(
        tmp_path / "feed", "2024-10-14", days=2, per_snapshot=4, new_per_snapshot=2, seed=0
    )
    snaps = timeline.select_snapshots(commits(repo, "feed.txt"), [0, 12], 60)
    assert len(snaps) == 4  # the 05:00 commits are dropped
    tl = timeline.build_timeline(repo, "feed.txt", snaps)
    assert tl["n_snapshots"].max() <= 4 and tl["url_raw"].is_unique
    first = tl.sort_values("first_seen").iloc[0]
    assert first["first_seen"] == pd.Timestamp("2024-10-14T00:00Z")


def test_assign_week_and_week_start():
    ts = pd.Series(
        pd.to_datetime(
            ["2024-10-14T00:00Z", "2024-10-20T23:59Z", "2024-10-21T00:00Z", "2025-01-01T00:00Z"]
        )
    )
    keys = timeline.assign_week(ts)
    assert keys.tolist() == [202442, 202442, 202443, 202501]
    assert [str(d) for d in timeline.week_start(keys)] == [
        "2024-10-14",
        "2024-10-14",
        "2024-10-21",
        "2024-12-30",
    ]


def test_weekly_subsample_caps_and_is_seeded():
    df = pd.DataFrame({"week_key": [1] * 10 + [2] * 3, "x": range(13)})
    a = timeline.weekly_subsample(df, 4, seed=1)
    assert a.groupby("week_key").size().to_dict() == {1: 4, 2: 3}
    assert a.equals(timeline.weekly_subsample(df, 4, seed=1))
