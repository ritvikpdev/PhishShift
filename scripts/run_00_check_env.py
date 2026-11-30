"""Step 0 entry point: check the toolchain, create the data and report folders, record versions."""

import json
import platform
import shutil
import subprocess
from importlib.metadata import version

from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track

log = get_logger("run_00")
DIR_KEYS = ("raw", "interim", "processed", "results", "figures", "demo")


def main() -> None:
    """Create folders from config paths and write reports/env_check.json."""
    cfg = load_config()
    with track("00_check_env", repo_path(cfg["paths"]["runtime"])):
        for key in DIR_KEYS:
            repo_path(cfg["paths"][key]).mkdir(parents=True, exist_ok=True)
        reqs = repo_path("requirements.txt").read_text().splitlines()
        names = [r.split("==")[0] for r in reqs if r and not r.startswith("#")]
        if shutil.which("git") is None:
            raise RuntimeError("git is required (feed timelines come from git history)")
        report = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "git": subprocess.run(
                ["git", "--version"], capture_output=True, text=True
            ).stdout.strip(),
            "packages": {n: version(n) for n in names},
        }
        out = repo_path("reports/env_check.json")
        out.write_text(json.dumps(report, indent=2) + "\n")
        log.info("python %s, %d packages, wrote %s", report["python"], len(names), out.name)


if __name__ == "__main__":
    main()
