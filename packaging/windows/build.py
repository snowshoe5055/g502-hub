"""Build the portable Windows .exe: python packaging/windows/build.py

Makes the icon and version resource from the app itself, then runs
PyInstaller with g502hub.spec. The result is dist/G502Hub.exe.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import about  # noqa: E402

VERSION_TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}), prodvers=({v}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'G502 Hub contributors'),
      StringStruct('FileDescription', 'G502 Hub'),
      StringStruct('FileVersion', '{text}'),
      StringStruct('InternalName', 'G502Hub'),
      StringStruct('LegalCopyright', 'GPL-3.0-or-later'),
      StringStruct('OriginalFilename', 'G502Hub.exe'),
      StringStruct('ProductName', 'G502 Hub'),
      StringStruct('ProductVersion', '{text}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main():
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    app = QApplication(sys.argv[:1])  # noqa: F841 (painting the icon needs it)
    from g502hub.gui.chrome import app_image
    if not app_image(256).save(str(build / "g502hub.ico")):
        sys.exit("couldn't write the icon")
    text = f"{about.VERSION}-win.{about.WINDOWS_BUILD}"
    nums = [int(n) for n in about.VERSION.split(".")] + [about.WINDOWS_BUILD]
    (build / "version.txt").write_text(VERSION_TEMPLATE.format(
        v=", ".join(str(n) for n in (nums + [0, 0, 0, 0])[:4]), text=text))
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(ROOT / "dist"), "--workpath", str(build / "pyinstaller"),
                    str(ROOT / "packaging/windows/g502hub.spec")], check=True)
    print("built", ROOT / "dist/G502Hub.exe")


if __name__ == "__main__":
    main()
