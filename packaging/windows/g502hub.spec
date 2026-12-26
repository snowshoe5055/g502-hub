# PyInstaller spec for the portable Windows build: one G502Hub.exe, no console.
# Build with:  python packaging/windows/build.py
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent.parent

a = Analysis(
    [str(ROOT / "packaging/windows/launch.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "g502hub/gui/assets"), "g502hub/gui/assets"),
        (str(ROOT / "g502hub/gui/translations/*.qm"), "g502hub/gui/translations"),
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "NOTICE.md"), "."),
    ],
    # Imported by name only on Windows, or only once they're needed
    hiddenimports=["g502hub.context_win", "g502hub.winhid", "g502hub.effects.sendinput", "g502hub.effects.screen_win",
                   "g502hub.gui.osd", "soundcard", "lupa.lua53"],
    excludes=["tkinter", "evdev", "dbus_fast", "gi", "pytest", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
              "PySide6.QtOpenGL", "PySide6.QtDBus", "win32com", "pythonwin"],
    noarchive=False,
)
# Files Windows 10 and later have anyway, and Qt parts the app never loads (opengl32sw alone is 20 MB)
SKIP = ("api-ms-win", "ucrtbase", "opengl32sw", "qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard", "qt6opengl", "d3dcompiler")
a.binaries = [b for b in a.binaries if not Path(b[0]).name.lower().startswith(SKIP)]
a.datas = [d for d in a.datas if "PySide6/translations" not in d[0].replace("\\", "/")]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="G502Hub",
    icon=str(ROOT / "build/g502hub.ico"),
    console=False,
    upx=False,
    version=str(ROOT / "build/version.txt"),
)
