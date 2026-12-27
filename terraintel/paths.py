"""Where TerraIntel keeps its data.

Everything lives in one folder outside the source checkout. On macOS that
matters: background jobs may not read ~/Documents, ~/Desktop or ~/Downloads, so
a scheduled run has to find its database, keys and logs somewhere else.
"""

import os
import sys
from pathlib import Path


def home() -> Path:
    """The data folder. TERRAINTEL_HOME overrides the per-user default."""
    override = os.environ.get("TERRAINTEL_HOME")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TerraIntel"
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "terraintel"


def ensure_home() -> Path:
    folder = home()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


def db_path() -> Path:
    return home() / "terraintel.db"


def env_path() -> Path:
    return home() / ".env"


def lock_path() -> Path:
    return home() / "run.lock"


def subfolder(name: str) -> Path:
    folder = ensure_home() / name
    folder.mkdir(exist_ok=True)
    return folder


def log_dir() -> Path:
    return subfolder("logs")


def briefs_dir() -> Path:
    return subfolder("briefs")


def backups_dir() -> Path:
    return subfolder("backups")
