"""Command prefix for the unattended DOS fixture runners."""
import os
from pathlib import Path


def dosbox():
    exe = os.getenv("DOSBOX", "dosbox")
    if Path(exe).stem.lower() == "dosbox-x":
        return [exe, "-silent", "-nopromptfolder", "-time-limit", "90"]
    return [exe]
