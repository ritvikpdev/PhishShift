"""Project-wide logging: one stderr handler on the `phishshift` logger, UTC timestamps."""

import logging
import os
import sys
import time

ROOT_NAME = "phishshift"
LEVEL_ENV = "PHISHSHIFT_LOG_LEVEL"
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_DATEFMT = "%Y-%m-%dT%H:%M:%SZ"


def _configure(root: logging.Logger) -> None:
    if any(getattr(h, "_phishshift", False) for h in root.handlers):
        return
    handler = logging.StreamHandler(sys.stderr)
    formatter = logging.Formatter(_FORMAT, datefmt=_DATEFMT)
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    handler._phishshift = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(os.environ.get(LEVEL_ENV, "INFO").upper())


def get_logger(name: str) -> logging.Logger:
    """Return `phishshift.<name>`; the shared handler is attached once."""
    root = logging.getLogger(ROOT_NAME)
    _configure(root)
    return root.getChild(name) if name else root
