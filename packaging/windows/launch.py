"""Entry point of the portable Windows build (PyInstaller freezes this file)."""

import faulthandler
import sys

from g502hub import about, paths

# There's no console, so messages and errors go to a file that can be sent along with a bug report
paths.data_dir().mkdir(parents=True, exist_ok=True)
log = open(paths.data_dir() / "log.txt", "w", buffering=1, encoding="utf-8", errors="replace")
sys.stdout = sys.stderr = log
faulthandler.enable(log)
print(f"G502 Hub {about.DISPLAY_VERSION}, Windows build {sys.getwindowsversion().build}")

from g502hub.gui.app import main  # noqa: E402

main()
