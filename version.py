"""The version is the date of the last commit, so `pipx upgrade` notices every change."""

import subprocess
from datetime import datetime, timezone
from pathlib import Path

COMMIT_TIME = "$Format:%ct$"  # filled in by GitHub in the .zip (see .gitattributes)


def _version() -> str:
    seconds = COMMIT_TIME
    if not seconds.isdigit():
        try:
            command = ["git", "log", "-1", "--format=%ct"]
            seconds = subprocess.check_output(command, cwd=Path(__file__).parent, text=True).strip()
        except (OSError, subprocess.CalledProcessError):
            return "0"
    date = datetime.fromtimestamp(int(seconds), timezone.utc)
    second = date.hour * 3600 + date.minute * 60 + date.second
    return f"{date.year}.{date.month}.{date.day}.{second}"


__version__ = _version()
