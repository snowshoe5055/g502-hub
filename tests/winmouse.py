"""A G502 X PLUS behind its LIGHTSPEED receiver, simulated on Windows named pipes.

A pipe opens, reads and writes like a HID collection, so the app's own Windows
device code (g502hub/winhid.py) runs unchanged against it. Its memory starts as
a real mouse's: fixtures/onboard-c095-probe-21.json and onboard-c095-probe.json.
"""

import ctypes
import ctypes.wintypes as wt
import itertools
import json
import threading
from pathlib import Path

from g502hub import onboard, winhid

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateNamedPipeW.restype = wt.HANDLE
k32.CreateNamedPipeW.argtypes = [wt.LPCWSTR] + [wt.DWORD] * 6 + [ctypes.c_void_p]
k32.ConnectNamedPipe.argtypes = [wt.HANDLE, ctypes.c_void_p]
k32.SetNamedPipeHandleState.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD), ctypes.c_void_p, ctypes.c_void_p]
DUPLEX, OVERLAPPED, MESSAGES = 0x3, 0x40000000, 0x4 | 0x2

FIXTURES = Path(__file__).parent / "fixtures"
_numbers = itertools.count()


class Mouse:
    """What the mouse remembers and answers. The receiver has it at index 1."""

    def __init__(self):
        user = json.loads((FIXTURES / "onboard-c095-probe-21.json").read_text())
        factory = json.loads((FIXTURES / "onboard-c095-probe.json").read_text())
        self.features = {int(f, 16): i for i, f in enumerate(user["features"])}
        self.ids = {i: f for f, i in self.features.items()}
        self.description = bytes.fromhex(user["description"])
        rom = bytes.fromhex(factory["sectors"]["0x0101"])
        rom_dir = (bytes.fromhex("010101ff010201ff") + b"\xff\xff").ljust(255, b"\xff")
        self.memory = {n: b"\xff" * 255 for n in range(16)}
        self.memory.update({0x0100: rom_dir, 0x0101: rom, 0x0102: rom})
        self.memory.update({int(k, 16): bytes.fromhex(v) for k, v in user["sectors"].items()})
        for n in range(2, 6):
            self.memory[n] = self.memory[1]
        self.mode, self.profile, self.dpi_index, self.dpi = 1, 1, 1, 1200
        self.lights, self.claimed, self.spying = [], False, False
        self.writing = None
        self.asleep = False
        self.damage_next_write = False
        self.lock = threading.Lock()

    def answer(self, feature, fn, p):
        """The reply's parameters; an int is a HID++ error."""
        f = self.ids.get(feature)
        if f == 0x0000:
            if fn == 0:
                return bytes([self.features.get(int.from_bytes(p[:2], "big"), 0)])
            return bytes([4, 2, p[2]])
        if f == 0x0003:
            return bytes([0]) if fn == 0 else b""
        if f == 0x0005:
            name = b"G502 X PLUS"
            return bytes([len(name)]) if fn == 0 else name[p[0]:p[0] + 16]
        if f == 0x1004:
            return bytes([0x0F, 0x02]) if fn == 0 else bytes([71, 4, 0])
        if f == 0x2201:
            if fn == 1:
                return bytes.fromhex("000064e0326400")
            if fn == 3:
                self.dpi = int.from_bytes(p[1:3], "big")
            return b"\0" + self.dpi.to_bytes(2, "big") + (1200).to_bytes(2, "big")
        if f == 0x8060:
            return bytes([0x8B]) if fn == 0 else bytes([1])
        if f == 0x8071:
            if fn == 0:
                if p[0] == 0xFF:
                    return bytes.fromhex("ffff010033000405")
                if p[1] == 0xFF:
                    return bytes.fromhex("00ff00010401")
                return bytes([0, p[1], 0, (0, 1, 0x0A, 3)[p[1]]])
            if fn == 5:
                self.claimed = p[1] != 0
            elif not self.claimed:
                return 0x05
            else:
                self.lights.append(bytes(p[:13]))
            return b""
        if f == 0x8110:
            self.spying = {1: True, 2: False}.get(fn, self.spying)
            return bytes([11])
        if f == 0x8100:
            return self.onboard(fn, p)
        return 0x07

    def onboard(self, fn, p):
        word = int.from_bytes(p[:2], "big")
        if fn == 0:
            return self.description
        if fn == 1:
            self.mode = p[0]
            return b""
        if fn == 2:
            return bytes([self.mode])
        if fn == 3:
            if not onboard.crc_ok(self.memory.get(word, b"\0" * 255)):
                return 0x02
            self.profile, self.dpi_index = word, self.memory[word][1]
            return b""
        if fn == 4:
            return self.profile.to_bytes(2, "big")
        if fn == 5:
            offset = int.from_bytes(p[2:4], "big")
            return 0x02 if word not in self.memory or offset > 239 else self.memory[word][offset:offset + 16]
        if fn == 6:
            self.writing = (word, bytearray(), int.from_bytes(p[4:6], "big"))
            return b""
        if fn == 7:
            self.writing[1].extend(p[:16])
            return b""
        if fn == 8:
            sector, data, size = self.writing
            data = bytes(data[:size])
            if self.damage_next_write:
                self.damage_next_write = False
                data = b"\x55" + data[1:]
            self.memory[sector] = data
            return b"" if onboard.crc_ok(data) else 0x04
        if fn == 11:
            return bytes([self.dpi_index])
        if fn == 12:
            self.dpi_index = p[0]
            return b""
        return 0x07


class Receiver:
    """Serves a Mouse on a long-report pipe and the receiver's own errors on a short-report one."""

    def __init__(self, mouse=None):
        self.mouse = mouse or Mouse()
        name = rf"\\.\pipe\g502hub-test-{k32.GetCurrentProcessId()}-{next(_numbers)}"
        self.long, self.short = name + "-long", name + "-short"
        self._stop = threading.Event()
        self._long, self._shorts, self._threads = [], [], []
        self._lock = threading.Lock()
        for path, serve in ((self.long, self._serve), (self.short, self._hold)):
            for _ in range(6):  # as many handles as the app has open at once
                pipe = k32.CreateNamedPipeW(path, DUPLEX | OVERLAPPED, MESSAGES, 255, 4096, 4096, 0, None)
                assert pipe != winhid.INVALID_HANDLE, ctypes.get_last_error()
                t = threading.Thread(target=serve, args=(pipe,), daemon=True)
                t.start()
                self._threads.append(t)

    def patch(self, monkeypatch):
        """Make the app find this receiver instead of real ones."""
        real_open = winhid._open

        def open_pipe(path, access):
            handle = real_open(path, winhid.GENERIC_READ | winhid.GENERIC_WRITE)
            k32.SetNamedPipeHandleState(handle, ctypes.byref(wt.DWORD(2)), None, None)  # one report per read
            return handle
        monkeypatch.setattr(winhid, "_open", open_pipe)
        monkeypatch.setattr(winhid, "short_sibling", lambda path: self.short)
        monkeypatch.setattr(winhid, "hidpp_nodes", lambda vid: [(self.long, 0xC547, "")])

    def close(self):
        self._stop.set()
        for t in self._threads:
            t.join(2)

    def _wait_connected(self, pipe, reader):
        ov = winhid.OVERLAPPED(hEvent=reader.event)
        if not k32.ConnectNamedPipe(pipe, ctypes.byref(ov)) and ctypes.get_last_error() == winhid.ERROR_IO_PENDING:
            while winhid._k32.WaitForSingleObject(reader.event, 50) != 0:
                if self._stop.is_set():  # Windows may still write to `ov`: wait until it's done with it
                    winhid._k32.CancelIoEx(pipe, ctypes.byref(ov))
                    winhid._k32.GetOverlappedResult(pipe, ctypes.byref(ov), ctypes.byref(wt.DWORD()), True)
                    return False
        return True

    @staticmethod
    def _send(pipe, data):
        event = winhid._k32.CreateEventW(None, True, False, None)
        ov, n = winhid.OVERLAPPED(hEvent=event), wt.DWORD()
        sent = winhid._k32.WriteFile(pipe, bytes(data), len(data), ctypes.byref(n), ctypes.byref(ov))
        if sent or ctypes.get_last_error() == winhid.ERROR_IO_PENDING:
            winhid._k32.GetOverlappedResult(pipe, ctypes.byref(ov), ctypes.byref(n), True)
        winhid._k32.CloseHandle(event)

    def _broadcast(self, pipes, data):
        with self._lock:
            for pipe in list(pipes):
                self._send(pipe, data)

    def _hold(self, pipe):
        reader = winhid._Reader(pipe, self.short)
        if self._wait_connected(pipe, reader):
            with self._lock:
                self._shorts.append(pipe)
            try:
                while not self._stop.is_set():
                    reader.start()  # nothing comes; it fails once the app closes its handle
                    if winhid._k32.WaitForSingleObject(reader.event, 50) == 0:
                        reader.take()
            except OSError:
                pass
            with self._lock:
                self._shorts.remove(pipe)
        reader.close()

    def _serve(self, pipe):
        reader = winhid._Reader(pipe, self.long)
        if not self._wait_connected(pipe, reader):
            reader.close()
            return
        with self._lock:
            self._long.append(pipe)
        try:
            while not self._stop.is_set():
                reader.start()
                if winhid._k32.WaitForSingleObject(reader.event, 50) == 0:
                    self._reply(reader.take())
        except OSError:  # the app closed its handle
            pass
        with self._lock:
            self._long.remove(pipe)
        reader.close()

    def _reply(self, r):
        assert len(r) == 20 and r[0] == 0x11, r.hex()  # Windows only takes whole long reports here
        if r[1] != 1 or self.mouse.asleep:
            self._broadcast(self._shorts, bytes([0x10, r[1], 0x8F, r[2], r[3], 0x09, 0x00]))
            return
        with self.mouse.lock:
            out = self.mouse.answer(r[2], r[3] >> 4, r[4:])
        head = bytes([0x11, 1, 0xFF, r[2], r[3], out]) if isinstance(out, int) else bytes([0x11, 1, r[2], r[3]]) + out
        self._broadcast(self._long, head.ljust(20, b"\0"))

    def press(self, mask):
        """The button spy's event for this set of pressed buttons."""
        if self.mouse.spying:
            head = bytes([0x11, 1, self.mouse.features[0x8110], 0x00]) + mask.to_bytes(2, "big")
            self._broadcast(self._long, head.ljust(20, b"\0"))
