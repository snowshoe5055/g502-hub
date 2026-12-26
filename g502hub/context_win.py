"""Windows sources for ContextWatcher: the foreground window and the running Steam game.

- The active window comes from GetForegroundWindow, polled twice a second.
  `app` is the executable's name without ".exe", lowercased (e.g. "chrome").
- Steam writes the id of the game it is running to
  HKCU\\Software\\Valve\\Steam\\RunningAppID (0 when none), which is cheaper
  and more reliable than reading other processes' environments.
- Media players (MPRIS on Linux) have no source here yet; window-title rules
  still see things like "YouTube" in a browser's title.
"""

import ctypes
import ctypes.wintypes as wt
import time
import winreg
from pathlib import Path

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.GetForegroundWindow.restype = wt.HWND
_user32.GetWindowTextLengthW.argtypes = [wt.HWND]
_user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
_k32.OpenProcess.restype = wt.HANDLE
_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
_k32.CloseHandle.argtypes = [wt.HANDLE]
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

STEAM_KEY = r"Software\Valve\Steam"


def process_name(pid):
    """Executable name of a process without .exe, lowercased, or ''."""
    h = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return Path(buf.value).stem.lower()
    finally:
        _k32.CloseHandle(h)


def foreground_window():
    """(app, title, pid) of the window in front."""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return "", "", None
    length = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buf, length + 1)
    pid = wt.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return process_name(pid.value), buf.value, pid.value or None


def _steam_value(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STEAM_KEY) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def steam_root():
    path = _steam_value("SteamPath")
    if path and (Path(path) / "steamapps").is_dir():
        return Path(path).resolve()
    return None


def running_appid():
    """The Steam game Steam says is running, or 0."""
    value = _steam_value("RunningAppID")
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


class WindowsScanner:
    """SteamScanner's scan() for Windows, from the registry instead of /proc."""

    def __init__(self, steam_scanner):
        self.steam = steam_scanner
        self._since = {}  # appid -> when we first saw it running

    def scan(self):
        appid = running_appid()
        if not appid or self.steam._skip(appid, False):
            self._since.clear()
            return {}
        started = self._since.setdefault(appid, time.monotonic())
        self._since = {appid: started}
        # The registry has no pid for the game; 0 stands in (never "focused")
        return {(appid, False): [(started, 0)]}


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD),
                ("szExeFile", wt.WCHAR * 260)]


_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
TH32CS_SNAPPROCESS = 0x2


def running_programs():
    """The names of all running programs, lowercase and without .exe."""
    snapshot = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == wt.HANDLE(-1).value:
        return set()
    names = set()
    try:
        entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        more = _k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.add(entry.szExeFile.lower().removesuffix(".exe"))
            more = _k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snapshot)
    return names
