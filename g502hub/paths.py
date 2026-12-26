"""Where the app keeps its files, per platform.

Linux follows the XDG base directories (~/.config, ~/.local/share); Windows
uses %APPDATA% for settings and %LOCALAPPDATA% for data.
"""

import os
import sys
from pathlib import Path

APP = "g502-hub"


def config_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / APP
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP


def data_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / APP
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / APP
