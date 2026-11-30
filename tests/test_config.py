import re

import pytest
import yaml

from src.config import REPO_ROOT, load_config, repo_path

DESIGN = REPO_ROOT / "docs" / "2026-11-30-phishshift-design.md"


def test_config_matches_design_doc_section_6():
    doc = DESIGN.read_text(encoding="utf-8")
    block = re.search(r"## 6\. config\.yaml.*?```yaml\n(.*?)```", doc, re.S).group(1)
    assert yaml.safe_load(block) == load_config()


def test_required_sections_present():
    cfg = load_config()
    for key in (
        "seed",
        "paths",
        "sources",
        "study",
        "layout",
        "modes",
        "network",
        "detect",
        "inject",
    ):
        assert key in cfg


def test_seeds_are_explicit_ints():
    cfg = load_config()
    assert isinstance(cfg["seed"], int)
    for key in ("calib_seeds", "check_seeds"):
        assert all(isinstance(s, int) for s in cfg["detect"][key])
    assert not set(cfg["detect"]["calib_seeds"]) & set(cfg["detect"]["check_seeds"])
    assert not set(cfg["inject"]["seeds"]) & set(cfg["detect"]["calib_seeds"])


def test_relative_path_resolves_from_repo_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert load_config()["headline_mode"] == "realistic"
    assert repo_path("data/raw") == REPO_ROOT / "data" / "raw"
    assert repo_path(tmp_path) == tmp_path


def test_non_mapping_config_raises(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("- just\n- a list\n")
    with pytest.raises(ValueError):
        load_config(bad)
