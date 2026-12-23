"""Command prefix for the unattended DOS fixture runners."""
import os
from pathlib import Path


def dosbox(*, time_limit=90):
    exe = os.getenv("DOSBOX", "dosbox")
    if Path(exe).stem.lower() == "dosbox-x":
        return [exe, "-silent", "-nopromptfolder", "-time-limit", str(time_limit)]
    return [exe]
