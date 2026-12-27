"""The scheduled run, as a launchd job on macOS."""

import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import paths

LABEL = "com.terraintel.run"
OLD_LABEL = "com.terraintel.dailyfetch"
PROTECTED = ("Documents", "Desktop", "Downloads")


class SchedulerError(Exception):
    pass


def plist_path(label: str = LABEL) -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"


def protected_folder(path: str) -> Optional[str]:
    """The macOS-protected folder this path is in, if any. Background jobs cannot read those."""
    for name in PROTECTED:
        if (Path.home() / name) in Path(path).absolute().parents:
            return name
    return None


def build_plist(times: List[str]) -> dict:
    log = str(paths.log_dir() / "scheduler.log")
    job = {
        "Label": LABEL,
        # caffeinate keeps the Mac awake until the run is finished.
        "ProgramArguments": ["/usr/bin/caffeinate", "-i", sys.executable, "-m", "terraintel",
                             "run", "--trigger", "scheduled"],
        "WorkingDirectory": str(paths.home()),
        "StartCalendarInterval": [{"Hour": int(t[:2]), "Minute": int(t[3:])} for t in times],
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "ProcessType": "Background",
    }
    if os.environ.get("TERRAINTEL_HOME"):
        job["EnvironmentVariables"] = {"TERRAINTEL_HOME": str(paths.home())}
    return job


def _launchctl(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/launchctl", *arguments], capture_output=True, text=True, timeout=30)


def _domain() -> str:
    return f"gui/{os.getuid()}"


def _require_mac() -> None:
    if sys.platform != "darwin":
        raise SchedulerError("scheduling is only built for macOS; elsewhere, have cron run: terraintel run")


def is_loaded(label: str = LABEL) -> bool:
    return sys.platform == "darwin" and _launchctl("print", f"{_domain()}/{label}").returncode == 0


def install(times: List[str]) -> List[str]:
    """Install or update the job, and retire the old one. Returns what was done."""
    _require_mac()
    for path in (sys.prefix, os.path.dirname(__file__), str(paths.home())):
        folder = protected_folder(path)
        if folder:
            raise SchedulerError(
                f"TerraIntel is running from {folder}, which macOS blocks background jobs from reading. "
                "Install it first with ./install.sh, then use that copy.")
    done = []
    if plist_path(OLD_LABEL).exists():
        _launchctl("bootout", f"{_domain()}/{OLD_LABEL}")
        kept = paths.backups_dir() / f"{OLD_LABEL}.plist"
        shutil.move(plist_path(OLD_LABEL), kept)
        done.append(f"Turned off the old daily job (its file is kept at {kept})")
    target = plist_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if is_loaded():
        _launchctl("bootout", f"{_domain()}/{LABEL}")
    target.write_bytes(plistlib.dumps(build_plist(times)))
    result = _launchctl("bootstrap", _domain(), str(target))
    if result.returncode != 0:
        raise SchedulerError(f"launchd refused the job: {result.stderr.strip() or result.returncode}")
    done.append(f"Scheduled a run every day at {', '.join(times)}")
    return done


def uninstall() -> bool:
    _require_mac()
    present = plist_path().exists()
    _launchctl("bootout", f"{_domain()}/{LABEL}")
    plist_path().unlink(missing_ok=True)
    return present


def status() -> dict:
    """Whether the job is installed, when it runs, and how it last ended."""
    info = {"installed": plist_path().exists(), "loaded": False, "times": [], "last_exit": None,
            "old_job": plist_path(OLD_LABEL).exists()}
    if info["installed"]:
        job = plistlib.loads(plist_path().read_bytes())
        info["times"] = [f"{t['Hour']:02}:{t['Minute']:02}" for t in job.get("StartCalendarInterval", [])]
    if sys.platform == "darwin":
        result = _launchctl("print", f"{_domain()}/{LABEL}")
        info["loaded"] = result.returncode == 0
        match = re.search(r"last exit code = (\d+)", result.stdout)
        info["last_exit"] = int(match.group(1)) if match else None
    return info
