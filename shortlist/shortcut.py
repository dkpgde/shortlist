"""Adds Shortlist to the Windows Start menu, and to the programs started at login."""
import os
import subprocess
import sys
from pathlib import Path

from .config import ConfigError

SCRIPT = """
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath($env:SL_FOLDER)) 'Shortlist.lnk'))
$link.TargetPath = $env:SL_PYTHON
$link.Arguments = $env:SL_ARGUMENTS
$link.WorkingDirectory = $env:SL_START
$link.IconLocation = $env:SL_ICON
$link.Save()
$link.FullName
"""


def create(config, login):
    if sys.platform != "win32":
        raise ConfigError("Shortcuts are only made on Windows. Elsewhere, start `shortlist` from your desktop's own settings")
    package = Path(__file__).parent
    values = {"SL_PYTHON": str(Path(sys.executable).with_name("pythonw.exe")),  # python without a console
              "SL_ARGUMENTS": f'-m shortlist --config "{config}"', "SL_START": str(package.parent), "SL_ICON": str(package / "shortlist.ico")}
    for folder in ["Programs"] + ["Startup"] * login:
        subprocess.run(["powershell", "-NoProfile", "-Command", SCRIPT], env=os.environ | values | {"SL_FOLDER": folder}, check=True)
