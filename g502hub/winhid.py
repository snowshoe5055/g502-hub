"""Windows HID access for HID++ (ctypes only, no extra packages).

Windows splits each HID interface into one device path per top-level
collection. Logitech mice expose HID++ short reports (0x10, 7 bytes) and long
reports (0x11, 20 bytes) as two collections on vendor usage page 0xFF00, and a
handle can only send the report sizes of its own collection. HID++ 2.0 accepts
every request as a long report, so requests go out on the long collection.
Receivers answer for a mouse they can't reach with a short report, so the short
collection of the same interface is read too.

Like hidraw, every open handle gets its own copy of each input report, so a
second handle (the button spy) never steals replies from the first.
"""

import ctypes
import ctypes.wintypes as wt
import re
import sys

if sys.platform != "win32":  # pragma: no cover
    raise ImportError("winhid is Windows only")

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_hid = ctypes.WinDLL("hid", use_last_error=True)
_setupapi = ctypes.WinDLL("setupapi", use_last_error=True)

INVALID_HANDLE = wt.HANDLE(-1).value
GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
FILE_SHARE_READ, FILE_SHARE_WRITE = 1, 2
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
ERROR_ACCESS_DENIED = 5
WAIT_OBJECT_0 = 0
DIGCF_PRESENT, DIGCF_DEVICEINTERFACE = 0x02, 0x10
HIDP_STATUS_SUCCESS = 0x00110000
VENDOR_PAGE = 0xFF00
SHORT_REPORT_SIZE, LONG_REPORT_SIZE = 7, 20


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD),
                ("Reserved", ctypes.c_void_p)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT), ("ProductID", wt.USHORT),
                ("VersionNumber", wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT),
                ("InputReportByteLength", wt.USHORT), ("OutputReportByteLength", wt.USHORT),
                ("FeatureReportByteLength", wt.USHORT), ("Reserved", wt.USHORT * 17),
                ("NumberLinkCollectionNodes", wt.USHORT),
                ("NumberInputButtonCaps", wt.USHORT), ("NumberInputValueCaps", wt.USHORT),
                ("NumberInputDataIndices", wt.USHORT),
                ("NumberOutputButtonCaps", wt.USHORT), ("NumberOutputValueCaps", wt.USHORT),
                ("NumberOutputDataIndices", wt.USHORT),
                ("NumberFeatureButtonCaps", wt.USHORT), ("NumberFeatureValueCaps", wt.USHORT),
                ("NumberFeatureDataIndices", wt.USHORT)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]


_k32.CreateFileW.restype = wt.HANDLE
_k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
_k32.CreateEventW.restype = wt.HANDLE
_k32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
_k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
_k32.GetOverlappedResult.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
_k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
_k32.WaitForSingleObject.restype = wt.DWORD
_k32.WaitForMultipleObjects.argtypes = [wt.DWORD, ctypes.POINTER(wt.HANDLE), wt.BOOL, wt.DWORD]
_k32.WaitForMultipleObjects.restype = wt.DWORD
_k32.CancelIoEx.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED)]
_k32.ResetEvent.argtypes = [wt.HANDLE]
_hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
_hid.HidD_GetAttributes.argtypes = [wt.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
_hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
_hid.HidP_GetCaps.restype = ctypes.c_long
_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                  wt.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                       ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                                       ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]


def _hid_paths():
    guid = GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = _setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not info or info == INVALID_HANDLE:
        return
    try:
        i = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA(cbSize=ctypes.sizeof(SP_DEVICE_INTERFACE_DATA))
            if not _setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), i, ctypes.byref(iface)):
                return
            i += 1
            needed = wt.DWORD()
            _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(iface), None, 0, ctypes.byref(needed), None)
            buf = ctypes.create_string_buffer(needed.value)
            # SP_DEVICE_INTERFACE_DETAIL_DATA_W.cbSize: 8 on 64-bit, 6 on 32-bit
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(iface), buf, needed, None, None):
                yield ctypes.wstring_at(ctypes.addressof(buf) + 4)
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(info)


def _describe(path):
    """(vid, pid, usage page, input report length) of a HID path, or None.

    Opened with no access rights, which Windows allows even for mice and
    keyboards it keeps for itself.
    """
    h = _k32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if h == INVALID_HANDLE:
        return None
    try:
        attrs = HIDD_ATTRIBUTES(Size=ctypes.sizeof(HIDD_ATTRIBUTES))
        if not _hid.HidD_GetAttributes(h, ctypes.byref(attrs)):
            return None
        pp = ctypes.c_void_p()
        if not _hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            return None
        try:
            caps = HIDP_CAPS()
            if _hid.HidP_GetCaps(pp, ctypes.byref(caps)) != HIDP_STATUS_SUCCESS:
                return None
        finally:
            _hid.HidD_FreePreparsedData(pp)
        return attrs.VendorID, attrs.ProductID, caps.UsagePage, caps.InputReportByteLength
    finally:
        _k32.CloseHandle(h)


def _collections(vid, report_size):
    """[(path, product id)] of this vendor's HID++ collections with reports of this size."""
    found = []
    marker = f"vid_{vid:04x}"
    for path in _hid_paths():
        if marker not in path.lower():
            continue
        d = _describe(path)
        if d and d[0] == vid and d[2] == VENDOR_PAGE and d[3] == report_size:
            found.append((path, d[1]))
    return found


def hidpp_nodes(vid):
    """[(path, product id, "")] of everything of this vendor that speaks HID++ long reports.

    Windows gives a mouse behind a receiver no device of its own, so it's found
    through the receiver.
    """
    return [(path, product, "") for path, product in _collections(vid, LONG_REPORT_SIZE)]


def interface_key(path):
    """What the collections of one interface have in common:
    ...&mi_02&col01#9&26fbe7a5&0&0000#{guid} and ...&col02#9&26fbe7a5&0&0001#{guid}."""
    path = path.lower().split("#{")[0]
    return re.sub(r"&col[0-9a-f]{2}", "", path).rpartition("&")[0]


def short_sibling(path):
    """The short-report collection of the same interface, or None."""
    m = re.search(r"vid_([0-9a-f]{4})", path.lower())
    if not m:
        return None
    key = interface_key(path)
    return next((p for p, _ in _collections(int(m.group(1), 16), SHORT_REPORT_SIZE) if interface_key(p) == key), None)


def _open(path, access):
    h = _k32.CreateFileW(path, access, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING,
                         FILE_FLAG_OVERLAPPED, None)
    if h == INVALID_HANDLE:
        raise _error(path)
    return h


def _error(path):
    err = ctypes.get_last_error()
    kind = PermissionError if err == ERROR_ACCESS_DENIED else OSError
    return kind(err, ctypes.FormatError(err).strip(), path)


class _Reader:
    """Overlapped reads of one collection. A pending read stays queued across
    calls, so no report is ever dropped."""

    def __init__(self, handle, path):
        self.handle, self.path = handle, path
        self.event = _k32.CreateEventW(None, True, False, None)
        self.buf = ctypes.create_string_buffer(64)
        self.ov = None

    def start(self):
        """Queue a read if none is pending. Its event is set once a report is there."""
        if self.ov is not None:
            return
        self.ov = OVERLAPPED(hEvent=self.event)
        _k32.ResetEvent(self.event)
        n = wt.DWORD()
        if not _k32.ReadFile(self.handle, self.buf, 64, ctypes.byref(n), ctypes.byref(self.ov)):
            if ctypes.get_last_error() != ERROR_IO_PENDING:
                self.ov = None
                raise _error(self.path)

    def take(self):
        """The report of a read whose event is set."""
        n = wt.DWORD()
        ok = _k32.GetOverlappedResult(self.handle, ctypes.byref(self.ov), ctypes.byref(n), False)
        self.ov = None
        if not ok:
            raise _error(self.path)
        return self.buf.raw[:n.value]

    def close(self):
        if self.ov is not None:
            _k32.CancelIoEx(self.handle, ctypes.byref(self.ov))
            n = wt.DWORD()
            _k32.GetOverlappedResult(self.handle, ctypes.byref(self.ov), ctypes.byref(n), True)
            self.ov = None
        _k32.CloseHandle(self.handle)
        _k32.CloseHandle(self.event)


class HidHandle:
    """A HID++ interface opened for overlapped reads and writes."""

    def __init__(self, path):
        self.path = path
        self.handle = _open(path, GENERIC_READ | GENERIC_WRITE)
        self._write_event = _k32.CreateEventW(None, True, False, None)
        self._readers = [_Reader(self.handle, path)]
        short = short_sibling(path)
        if short is not None:
            try:
                self._readers.append(_Reader(_open(short, GENERIC_READ), short))
            except OSError:
                pass  # only errors from a receiver come this way; without them requests time out

    def close(self):
        if self.handle is not None:
            for reader in self._readers:
                reader.close()
            _k32.CloseHandle(self._write_event)
            self.handle = None

    def write(self, data):
        data = bytes(data)
        if data[0] == 0x10:  # short report: resend as long, see the module docstring
            data = b"\x11" + data[1:]
        data = data.ljust(LONG_REPORT_SIZE, b"\0")
        buf = ctypes.create_string_buffer(data, len(data))
        ov = OVERLAPPED(hEvent=self._write_event)
        _k32.ResetEvent(self._write_event)
        n = wt.DWORD()
        if not _k32.WriteFile(self.handle, buf, len(data), ctypes.byref(n), ctypes.byref(ov)):
            if ctypes.get_last_error() != ERROR_IO_PENDING:
                raise _error(self.path)
            if _k32.WaitForSingleObject(self._write_event, 1000) != WAIT_OBJECT_0:
                _k32.CancelIoEx(self.handle, ctypes.byref(ov))
                _k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(n), True)
                raise TimeoutError("HID write timed out")
            if not _k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(n), False):
                raise _error(self.path)
        return n.value

    def read(self, timeout):
        """One input report, or None after `timeout` seconds."""
        for reader in self._readers:
            reader.start()
        events = (wt.HANDLE * len(self._readers))(*(r.event for r in self._readers))
        n = _k32.WaitForMultipleObjects(len(events), events, False, max(0, int(timeout * 1000)))
        if n >= WAIT_OBJECT_0 + len(events):  # timed out
            return None
        return self._readers[n - WAIT_OBJECT_0].take()
