"""Macro playback on Windows: evdev-style events turned into SendInput calls.

The macro player speaks Linux input codes (EV_KEY/EV_REL with evdev key
codes). Keyboard codes 1-88 are PC set-1 scan codes already; the others map
to an extended scan code or a virtual-key code below. Scan codes keep macros
independent of the keyboard layout, as uinput does on Linux.
"""

import ctypes
import ctypes.wintypes as wt
import threading

from ..keys import EXTENDED_SCAN

EV_KEY, EV_REL = 0x01, 0x02
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0x00, 0x01, 0x06, 0x08

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x0001, 0x0002, 0x0008
MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE = 0x0001, 0x8000
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x01000
WHEEL_DELTA = 120
XBUTTON1, XBUTTON2 = 1, 2

# evdev code -> virtual-key code, for keys without a plain scan code
VIRTUAL_KEYS = {
    119: 0x13,                                                   # pause
    **{183 + n: 0x7C + n for n in range(12)},                    # F13-F24
    164: 0xB3, 163: 0xB0, 165: 0xB1, 166: 0xB2,                  # play-pause, next, previous, stop
    113: 0xAD, 115: 0xAF, 114: 0xAE,                             # mute, volume up, volume down
    140: 0xB7, 144: 0xB6, 155: 0xB4,                             # calculator, file browser, mail
    172: 0xAC, 158: 0xA6, 159: 0xA7, 173: 0xA8, 217: 0xAA,       # browser home/back/forward/refresh/search
}
# BTN_LEFT, RIGHT, MIDDLE, SIDE, EXTRA -> (down flag, up flag, mouseData)
BUTTONS = {
    0x110: (0x0002, 0x0004, 0), 0x111: (0x0008, 0x0010, 0), 0x112: (0x0020, 0x0040, 0),
    0x113: (0x0080, 0x0100, XBUTTON1), 0x114: (0x0080, 0x0100, XBUTTON2),
}

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wt.UINT
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
_user32.GetAsyncKeyState.restype = _user32.GetKeyState.restype = ctypes.c_short


def to_inputs(type_, code, value):
    """INPUT structures for one evdev-style event ([] when Windows has no equivalent)."""
    if type_ == EV_KEY:
        if code in BUTTONS:
            down, up, data = BUTTONS[code]
            return [INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(mouseData=data, dwFlags=down if value else up))]
        up = 0 if value else KEYEVENTF_KEYUP
        if code in VIRTUAL_KEYS:
            return [INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VIRTUAL_KEYS[code], dwFlags=up))]
        if code in EXTENDED_SCAN:
            return [INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(
                wScan=EXTENDED_SCAN[code], dwFlags=KEYEVENTF_SCANCODE | KEYEVENTF_EXTENDEDKEY | up))]
        if 1 <= code <= 88:
            return [INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wScan=code, dwFlags=KEYEVENTF_SCANCODE | up))]
        return []
    if type_ == EV_REL:
        if code == REL_WHEEL:
            return [INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(
                mouseData=ctypes.c_uint32(value * WHEEL_DELTA).value, dwFlags=MOUSEEVENTF_WHEEL))]
        if code == REL_HWHEEL:
            return [INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(
                mouseData=ctypes.c_uint32(value * WHEEL_DELTA).value, dwFlags=MOUSEEVENTF_HWHEEL))]
        if code == REL_X:
            return [INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=value, dwFlags=MOUSEEVENTF_MOVE))]
        if code == REL_Y:
            return [INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dy=value, dwFlags=MOUSEEVENTF_MOVE))]
    return []


def _send(inputs):
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    if _user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT)) != len(inputs):
        raise OSError(ctypes.get_last_error(), "Windows blocked the input (is a program run as administrator in front?)")


class SendInputBackend:
    """The macro player's device interface (write/syn/close) on top of SendInput."""

    def __init__(self):
        self._pending = []

    def write(self, type_, code, value):
        self._pending.extend(to_inputs(type_, code, value))

    def syn(self):
        pending, self._pending = self._pending, []
        _send(pending)

    def close(self):
        self._pending = []


class SendInputSink:
    """The Lua engine's input (effects/sink.py Sink) on top of SendInput."""

    def __init__(self):
        self._lock = threading.Lock()

    def _emit(self, *events):
        with self._lock:
            _send([i for event in events for i in to_inputs(*event)])

    def key(self, code, down):
        self._emit((EV_KEY, int(code), 1 if down else 0))

    button = key

    def rel(self, dx, dy):
        if dx or dy:
            with self._lock:
                _send([INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=int(dx), dy=int(dy), dwFlags=MOUSEEVENTF_MOVE))])

    def wheel(self, clicks):
        if clicks:
            self._emit((EV_REL, REL_WHEEL, int(clicks)))

    def abs_to(self, x, y):
        x, y = (max(0, min(65535, int(v))) for v in (x, y))
        with self._lock:
            _send([INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=x, dy=y, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE))])

    def close(self):
        pass


def cursor_position():
    """The pointer on the main screen, scaled to 0..65535, or None."""
    point = wt.POINT()
    if not _user32.GetCursorPos(ctypes.byref(point)):
        return None
    w, h = _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)
    if w < 2 or h < 2:
        return None
    return tuple(max(0, min(65535, round(v * 65535 / (size - 1)))) for v, size in ((point.x, w), (point.y, h)))


# evdev modifier codes and lock names -> virtual-key codes
MODIFIER_VK = {29: 0xA2, 97: 0xA3, 42: 0xA0, 54: 0xA1, 56: 0xA4, 100: 0xA5, 125: 0x5B, 126: 0x5C}
LOCK_VK = {"capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91}


def modifier_down(code):
    vk = MODIFIER_VK.get(int(code))
    return vk is not None and bool(_user32.GetAsyncKeyState(vk) & 0x8000)


def lock_on(name):
    vk = LOCK_VK.get(str(name).strip().lower())
    return vk is not None and bool(_user32.GetKeyState(vk) & 1)
