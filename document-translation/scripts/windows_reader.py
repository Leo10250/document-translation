"""Optional adapter for a visible, foreground reader window on Windows."""

import ctypes
from ctypes import wintypes
import hashlib
import re
import sys
from urllib.parse import parse_qs, urlsplit

from PIL import ImageGrab


KEYS = {"left": 0x25, "right": 0x27, "pageup": 0x21, "pagedown": 0x22}


def brave_book_title(title):
    book, separator, browser = title.rpartition(" - ")
    if not separator or browser != "Brave" or not book.strip():
        raise RuntimeError("Focus a Brave window with a titled ebook before the countdown ends")
    return book.strip()


def document_id(url):
    """Keep a fingerprint of the public document address, never the URL itself."""
    address = urlsplit(url or "")
    if address.scheme not in ("https", "http", "file") or not address.path:
        raise RuntimeError("No usable reader document address. Use an explicit profile and index.")
    # BookWalker keeps the same content ID across reader settings and positions.
    content_id = parse_qs(address.query).get("cid")
    if address.hostname == "viewer.bookwalker.jp" and content_id:
        identity = "bookwalker:" + content_id[0]
    else:
        identity = address._replace(fragment="").geturl()
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def verify_brave_process(user, handle):
    """Check the foreground window's executable once when auto-selecting a book."""
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    )
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    process = kernel.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        path = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(path))
        if not kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        if path.value.split("\\")[-1].casefold() != "brave.exe":
            raise RuntimeError("Auto capture requires the foreground Brave browser window")
    finally:
        kernel.CloseHandle(process)


def parse_counter(names):
    """Only accept one standalone current/total text node in the active document."""
    matches = []
    for name in names:
        match = re.fullmatch(r"\s*([0-9]{1,9})\s*/\s*([0-9]{1,9})\s*", name or "")
        if match:
            matches.append(tuple(map(int, match.groups())))
    if len(matches) > 1:
        raise RuntimeError("Multiple reader counters found in the active document")
    if not matches:
        return None
    current, total = matches[0]
    if not 1 <= current <= total:
        raise RuntimeError(f"Invalid reader counter {current}/{total}")
    return current, total


class DocumentCounter:
    """Read public text from the selected browser window via Windows UI Automation."""

    def __init__(self, *, identify=False):
        try:
            import comtypes.client as client
        except ImportError as exc:
            raise RuntimeError("Reader counters require comtypes. Run python -m pip install comtypes") from exc
        uia = client.GetModule("UIAutomationCore.dll")
        self.api = client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
        self.descendants = uia.TreeScope_Descendants
        self.document = self.api.CreatePropertyCondition(uia.UIA_ControlTypePropertyId, uia.UIA_DocumentControlTypeId)
        self.text = self.api.CreatePropertyCondition(uia.UIA_ControlTypePropertyId, uia.UIA_TextControlTypeId)
        self.cache = self.api.CreateCacheRequest()
        self.cache.AddProperty(uia.UIA_NamePropertyId)
        self.address_property = uia.UIA_ValueValuePropertyId if identify else None
        self.document_id = None

    def read(self, handle):
        # Brave replaces the counter node on navigation. Fetch fresh cached names
        # in one query, scoped to the document so browser chrome cannot match.
        window = self.api.ElementFromHandle(handle)
        document = window.FindFirst(self.descendants, self.document)
        if not document:
            return None
        nodes = document.FindAllBuildCache(self.descendants, self.text, self.cache)
        position = parse_counter(nodes.GetElement(i).CachedName for i in range(nodes.Length))
        if position is not None and self.address_property:
            try:
                current_id = document_id(document.GetCurrentPropertyValue(self.address_property))
            except RuntimeError:
                return None  # A transiently unavailable address provides no identity.
            if self.document_id is not None and current_id != self.document_id:
                raise RuntimeError("Brave reader document changed during automatic capture")
            self.document_id = current_id
        return position


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t),
    ]


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t),
    ]


class InputData(ctypes.Union):
    _fields_ = [("keyboard", KeyboardInput), ("mouse", MouseInput)]


class Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("data", InputData)]


class WindowsReader:
    def __init__(self, title_fragment, *, key=None):
        if sys.platform != "win32":
            raise RuntimeError("Live capture with this adapter requires Windows. Import saved images on this host.")
        if key is not None and key not in KEYS:
            raise ValueError(f"Unknown reader key: {key}")
        self.title_fragment = title_fragment.casefold() if title_fragment is not None else None
        self.window_title = None
        self.key = key
        self._counter = None
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        self.user.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        self.user.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
        self.user.IsIconic.argtypes = (wintypes.HWND,)
        self.user.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int)
        self.user.SendInput.restype = wintypes.UINT
        self.user.SetProcessDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
        self.user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        self.handle = self.user.GetForegroundWindow()
        self.geometry = self._verify_window()
        if self.title_fragment is None:
            verify_brave_process(self.user, self.handle)
            self.book_title = brave_book_title(self.window_title)

    def _verify_window(self):
        if (not self.handle or self.user.GetForegroundWindow() != self.handle
                or self.user.IsIconic(self.handle)):
            raise RuntimeError("The selected reader lost focus or became minimized")
        title = ctypes.create_unicode_buffer(1024)
        length = self.user.GetWindowTextW(self.handle, title, len(title))
        if self.title_fragment is None:
            if not length or length == len(title) - 1:
                raise RuntimeError("Cannot read the full Brave window title")
            if self.window_title is None:
                self.window_title = title.value
            elif self.window_title != title.value:
                raise RuntimeError("Brave title changed during automatic book capture")
        elif self.title_fragment not in title.value.casefold():
            raise RuntimeError("The foreground window title no longer matches the capture profile")
        bounds = wintypes.RECT()
        if not self.user.GetWindowRect(self.handle, ctypes.byref(bounds)):
            raise RuntimeError("Cannot determine the reader window bounds")
        return bounds.left, bounds.top, bounds.right, bounds.bottom

    def _verify_geometry(self):
        if self._verify_window() != self.geometry:
            raise RuntimeError("Reader geometry changed during capture")

    def grab(self):
        self._verify_geometry()
        frame = ImageGrab.grab(bbox=self.geometry, all_screens=True)
        self._verify_geometry()
        return frame

    def reader_position(self):
        from _ctypes import COMError

        self._verify_geometry()
        try:
            if self._counter is None:
                self._counter = DocumentCounter(identify=self.title_fragment is None)
            position = self._counter.read(self.handle)
        except COMError as exc:
            # UIA_E_ELEMENTNOTAVAILABLE during a turn: Brave replaced a node
            # between enumeration and reading its name. Retry within the page wait.
            if exc.hresult & 0xFFFFFFFF != 0x80040201:
                raise RuntimeError(f"Windows could not read the browser's accessibility tree: {exc}") from exc
            position = None
        self._verify_geometry()
        return position

    @property
    def book_identity(self):
        return {"title": self.book_title, "document_id": self._counter.document_id}

    def pointer_position(self):
        """Window-relative physical pixels; read only, never move/hide the cursor."""
        self._verify_geometry()
        point = wintypes.POINT()
        if not self.user.GetCursorPos(ctypes.byref(point)):
            raise RuntimeError('Cannot verify the capture pointer position')
        return point.x - self.geometry[0], point.y - self.geometry[1]

    def advance(self):
        self._verify_geometry()
        if self.key is None:
            raise RuntimeError("This reader is configured for observation only")
        vk = KEYS[self.key]
        keys = (Input * 2)(
            Input(1, InputData(keyboard=KeyboardInput(vk, 0, 0x01, 0, 0))),
            Input(1, InputData(keyboard=KeyboardInput(vk, 0, 0x03, 0, 0))),
        )
        if self.user.SendInput(2, keys, ctypes.sizeof(Input)) != 2:
            raise RuntimeError("Windows did not accept the page-turn input")
