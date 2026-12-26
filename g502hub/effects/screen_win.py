"""Screen frames for lighting on Windows: the main screen, shrunk by GDI as it's copied."""

import ctypes
import ctypes.wintypes as wt
import threading

import numpy as np

SRCCOPY = 0x00CC0020
HALFTONE = 4  # averages the pixels it drops, so small bright things don't flicker
SM_CXSCREEN, SM_CYSCREEN = 0, 1

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
_user32.GetDC.restype = wt.HDC
_user32.GetDC.argtypes = [wt.HWND]
_user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
_gdi32.CreateCompatibleDC.restype = wt.HDC
_gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
_gdi32.DeleteDC.argtypes = [wt.HDC]
_gdi32.CreateDIBSection.restype = wt.HBITMAP
_gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
_gdi32.SelectObject.restype = wt.HGDIOBJ
_gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
_gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
_gdi32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]
_gdi32.StretchBlt.argtypes = [wt.HDC] + [ctypes.c_int] * 4 + [wt.HDC] + [ctypes.c_int] * 4 + [wt.DWORD]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


def screen_size():
    return _user32.GetSystemMetrics(SM_CXSCREEN), _user32.GetSystemMetrics(SM_CYSCREEN)


class GdiPump:
    """Copies the main screen `fps` times a second and keeps the latest small RGB frame."""

    def __init__(self, size, fps, on_error=None):
        self.size, self.fps, self.on_error = size, fps, on_error
        self._frame = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        """Returns the size of the screen."""
        self._thread = threading.Thread(target=self._run, daemon=True, name="g502hub-screen")
        self._thread.start()
        return screen_size()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
            self._thread = None

    def frame(self):
        return self._frame

    def _run(self):
        try:
            self._copy_frames()
        except Exception as e:
            if self.on_error:
                self.on_error(f"Screen capture failed: {e}")

    def _copy_frames(self):
        w, h = self.size
        header = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h, biPlanes=1, biBitCount=32)
        bits = ctypes.c_void_p()
        target = _gdi32.CreateCompatibleDC(None)
        bitmap = _gdi32.CreateDIBSection(target, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not bitmap:
            _gdi32.DeleteDC(target)
            raise OSError("no memory for the picture")
        old = _gdi32.SelectObject(target, bitmap)
        _gdi32.SetStretchBltMode(target, HALFTONE)
        try:
            while not self._stop.wait(1 / self.fps):
                sw, sh = screen_size()  # games change it
                screen = _user32.GetDC(None)
                try:
                    ok = _gdi32.StretchBlt(target, 0, 0, w, h, screen, 0, 0, sw, sh, SRCCOPY)
                finally:
                    _user32.ReleaseDC(None, screen)
                if not ok:  # e.g. the lock screen: keep the last frame
                    continue
                _gdi32.GdiFlush()
                bgrx = np.frombuffer(ctypes.string_at(bits, w * h * 4), np.uint8).reshape(h, w, 4)
                self._frame = bgrx[:, :, 2::-1].copy()
        finally:
            _gdi32.SelectObject(target, old)
            _gdi32.DeleteObject(bitmap)
            _gdi32.DeleteDC(target)
