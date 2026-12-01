import json

from src import freeze


def test_manifest_hashes_outputs_and_inputs_and_detects_changes(tmp_path):
    inp = tmp_path / "data" / "r.parquet"
    out = tmp_path / "reports" / "fig.png"
    inp.parent.mkdir()
    out.parent.mkdir()
    inp.write_bytes(b"results")
    out.write_bytes(b"figure")
    m = freeze.manifest({out: [inp]}, tmp_path, {"status": "provisional", "source": "x"}, "abc")
    assert m["frozen"] is False and m["commit"] == "abc"
    f = m["files"][0]
    assert f["path"] == "reports/fig.png" and f["inputs"][0]["path"] == "data/r.parquet"
    assert f["sha256"] == freeze.sha256(out) and len(f["sha256"]) == 64
    assert freeze.manifest({out: []}, tmp_path, {"status": "final"}, "abc")["frozen"] is True
    path = tmp_path / "manifest.json"
    freeze.write_manifest(m, path)
    assert json.loads(path.read_text())["files"][0]["bytes"] == 6
    assert freeze.check_manifest(path, tmp_path)["ok"].all()
    inp.write_bytes(b"changed")
    chk = freeze.check_manifest(path, tmp_path).set_index("path")["ok"]
    assert not chk["data/r.parquet"] and chk["reports/fig.png"]


def test_git_commit_outside_a_repo(tmp_path):
    assert freeze.git_commit(tmp_path) == "unknown"
