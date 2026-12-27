"""Desktop notifications."""

import logging
import subprocess
import sys

log = logging.getLogger(__name__)

# The text travels as arguments, never as part of the script, so a headline
# cannot run AppleScript.
_SCRIPT = ("on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run")


def notify(title: str, message: str) -> bool:
    if sys.platform == "darwin":
        command = ["/usr/bin/osascript"]
        for line in _SCRIPT:
            command += ["-e", line]
        command += [title, message[:230]]
    elif sys.platform.startswith("linux"):
        command = ["notify-send", "--", title, message[:230]]
    else:
        return False
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=15)
        return True
    except (OSError, subprocess.SubprocessError):
        log.warning("could not show a notification", exc_info=True)
        return False
