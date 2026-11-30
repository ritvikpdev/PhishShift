"""Load the project configuration (config.yaml)."""

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def repo_path(path: str | Path) -> Path:
    """Resolve a path from config.yaml against the repository root (absolute paths pass through)."""
    p = Path(path)
    return p if p.is_absolute() else REPO_ROOT / p


def load_config(path: str | Path = "config.yaml") -> dict[str, Any]:
    """Read the YAML config; a relative `path` resolves against the repository root."""
    p = repo_path(path)
    with p.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict):
        raise ValueError(f"{p}: expected a mapping at the top level")
    return cfg
