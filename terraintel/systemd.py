"""Background jobs on Linux: the scheduled run and the dashboard, as systemd user units.

User units need no administrator rights. They stop when their user logs out, though, unless the user is
allowed to "linger", so turning a job on asks for that too.
"""

import getpass
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import paths

RUN, TIMER, WEB = "terraintel.service", "terraintel.timer", "terraintel-web.service"


class JobError(Exception):
    """A background job could not be set up."""


def units_dir() -> Path:
    return Path.home() / ".config" / "systemd" / "user"


def _systemctl(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *arguments], capture_output=True, text=True, timeout=60)


def _loginctl(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["loginctl", *arguments], capture_output=True, text=True, timeout=30)


def available() -> bool:
    return shutil.which("systemctl") is not None


def _quote(text: str) -> str:
    """One word for a unit file, where a % would otherwise start a placeholder."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def _command(*arguments: str) -> str:
    words = (sys.executable, "-m", "terraintel", *arguments)
    return " ".join(_quote(word) for word in words).replace("$", "$$")  # a $ would start a variable


def _environment() -> str:
    # The folder is always spelled out: the job does not see variables that were set in a shell.
    # Without the second one, each of the many threads keeps its own spare memory, too much for a 1 GB server.
    return _quote(f"TERRAINTEL_HOME={paths.home()}") + " MALLOC_ARENA_MAX=2"


def build_run() -> str:
    log = str(paths.log_dir() / "scheduler.log").replace("%", "%%")
    return f"""[Unit]
Description=TerraIntel news run

[Service]
Type=oneshot
Environment={_environment()}
ExecStart={_command("run", "--trigger", "scheduled")}
StandardOutput=append:{log}
StandardError=inherit
Nice=10
"""


def build_timer(times: List[str]) -> str:
    calendar = "\n".join(f"OnCalendar=*-*-* {t}:00" for t in times)
    # Persistent: a run missed while the computer was off starts when it is back on.
    return f"""[Unit]
Description=TerraIntel news run every day

[Timer]
{calendar}
AccuracySec=1s
Persistent=true

[Install]
WantedBy=timers.target
"""


def build_web(port: int, names: List[str]) -> str:
    extra = [word for name in names for word in ("--name", name)]
    return f"""[Unit]
Description=TerraIntel dashboard

[Service]
Environment={_environment()}
ExecStart={_command("web", "--port", str(port), *extra)}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
"""


def _require() -> None:
    if not available():
        raise JobError("this needs systemd. Without it, have cron run: terraintel run --trigger scheduled")
    result = _systemctl("show", "--property=Version")
    if result.returncode != 0:
        raise JobError("systemd did not answer for this user. Log in as this user directly, for example over SSH, "
                       f"rather than through sudo or su. ({result.stderr.strip()})")


def _turn_on(units: Dict[str, str], start: str) -> None:
    units_dir().mkdir(parents=True, exist_ok=True)
    for name, text in units.items():
        (units_dir() / name).write_text(text, "utf-8")
    # "enable" survives a restart of the computer. "restart" also applies a changed file.
    for arguments in (("daemon-reload",), ("enable", start), ("restart", start)):
        result = _systemctl(*arguments)
        if result.returncode != 0:
            raise JobError(f"systemd refused the job: {result.stderr.strip() or result.returncode}")


def _turn_off(names: List[str], stop: str) -> bool:
    _require()
    present = (units_dir() / stop).exists()
    if present:
        _systemctl("disable", "--now", stop)
    for name in names:
        (units_dir() / name).unlink(missing_ok=True)
    _systemctl("daemon-reload")
    return present


def _linger() -> str:
    """Let this user's jobs run while nobody is logged in. Returns a warning if that needs an administrator."""
    user = getpass.getuser()
    if "Linger=yes" in _loginctl("show-user", user, "--property=Linger").stdout or _loginctl("enable-linger").returncode == 0:
        return ""
    return f"It stops when you log out, until you run this once:\n  sudo loginctl enable-linger {user}"


def schedule(times: List[str]) -> List[str]:
    """Install or update the daily run. Returns what was done."""
    _require()
    _turn_on({RUN: build_run(), TIMER: build_timer(times)}, TIMER)
    # Servers are often set to UTC, so say which clock the times are on.
    zone = time.strftime("%Z")
    return [line for line in (f"Scheduled a run every day at {', '.join(times)} ({zone} time)", _linger()) if line]


def unschedule() -> bool:
    return _turn_off([RUN, TIMER], TIMER)


def schedule_status() -> dict:
    info = {"installed": False, "loaded": False, "times": [], "last_exit": None}
    try:
        info["times"] = re.findall(r"^OnCalendar=\*-\*-\* (\d\d:\d\d):00$", (units_dir() / TIMER).read_text("utf-8"), re.M)
    except FileNotFoundError:
        return info
    info["installed"] = True
    if available():
        info["loaded"] = _systemctl("is-active", TIMER).returncode == 0
        shown = dict(line.partition("=")[::2] for line in
                     _systemctl("show", RUN, "--property=ExecMainStatus,ExecMainExitTimestamp").stdout.splitlines())
        if shown.get("ExecMainExitTimestamp"):  # empty until the job has run since the computer started
            info["last_exit"] = int(shown.get("ExecMainStatus") or 0)
    return info


def _answers(port: int, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=5).close()
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(1)


def keep_dashboard(port: int, names: List[str]) -> List[str]:
    """Run the dashboard in the background from now on. Returns what was done."""
    _require()
    _systemctl("stop", WEB)
    if _answers(port, 0):
        raise JobError(f"something else is already using port {port}. Stop it, or choose another with --port")
    _turn_on({WEB: build_web(port, names)}, WEB)
    if not _answers(port, 60):
        raise JobError(f"the dashboard did not start. To see why, run: journalctl --user -u {WEB} -n 20")
    return [line for line in (f"The dashboard now stays on at http://127.0.0.1:{port}", _linger()) if line]


def stop_dashboard() -> bool:
    return _turn_off([WEB], WEB)


def dashboard_port() -> Optional[int]:
    """The port of the background dashboard, or None when it is not running."""
    try:
        found = re.search(r'"--port" "(\d+)"', (units_dir() / WEB).read_text("utf-8"))
    except FileNotFoundError:
        return None
    return int(found.group(1)) if found and available() and _systemctl("is-active", WEB).returncode == 0 else None
