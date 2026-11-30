"""Every function in design section 5 exists with exactly the documented parameters."""

import importlib
import inspect
import re
from collections import defaultdict

import pytest

from src.config import REPO_ROOT

DESIGN = REPO_ROOT / "docs" / "2026-11-30-phishshift-design.md"
SIG = re.compile(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\(((?:[^()]|\(\))*)\)")
METHODS = re.compile(r"\b([A-Z]\w*)\.(\w+)/(\w+)\b")


def _design_code() -> dict[str, str]:
    """Signature text per module from the python block of section 5."""
    sec = DESIGN.read_text(encoding="utf-8").split("## 5. Modules", 1)[1].split("## 6.", 1)[0]
    code = re.search(r"```python\n(.*?)```", sec, re.S).group(1)
    module, chunks = None, defaultdict(str)
    for line in code.splitlines():
        header = re.match(r"#\s*src/(\w+)\.py(?:\s*\(optional\))?\s*(.*)", line)
        if header:
            module, line = header.group(1), header.group(2)
        elif line.lstrip().startswith("#"):
            body = line.lstrip()[1:].strip()
            if not body or body.startswith("#"):
                continue  # a comment, not a continued signature
            line = body
        chunks[module] += " " + re.sub(r"\s+#.*$", "", line)
    return chunks


def _params(text: str) -> list[str]:
    names = []
    for part in text.split(","):
        part = part.strip()
        if part and part != "*":
            names.append(re.split(r"[:=]", part)[0].strip())
    return names


def _cases():
    for module, text in _design_code().items():
        for name, args in SIG.findall(text):
            yield pytest.param(module, name, _params(args), id=f"{module}.{name}")
        for cls, *methods in METHODS.findall(text):
            for meth in methods:
                yield pytest.param(module, f"{cls}.{meth}", None, id=f"{module}.{cls}.{meth}")


@pytest.mark.parametrize(("module", "name", "params"), list(_cases()))
def test_signature_matches_design(module, name, params):
    obj = importlib.import_module(f"src.{module}")
    for part in name.split("."):
        assert hasattr(obj, part), f"src.{module} has no {name}"
        obj = getattr(obj, part)
    if params is None:
        assert callable(obj)
        return
    actual = [p for p in inspect.signature(obj).parameters if p not in ("self", "cls")]
    assert actual == params


def test_contract_covers_every_module():
    modules = set(_design_code())
    assert {"net", "benign", "streams", "radar", "detect", "inject", "enrich"} <= modules
    assert len(list(_cases())) > 90
