"""Optional adapter for a visible, foreground reader window on Windows."""

import ctypes
from ctypes import wintypes
import sys

from PIL import ImageGrab


KEYS = {"left": 0x25, "right": 0x27, "pageup": 0x21, "pagedown": 0x22}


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
        self.title_fragment = title_fragment.casefold()
        self.key = key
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

    def _verify_window(self):
        if (not self.handle or self.user.GetForegroundWindow() != self.handle
                or self.user.IsIconic(self.handle)):
            raise RuntimeError("The selected reader lost focus or became minimized")
        title = ctypes.create_unicode_buffer(1024)
        self.user.GetWindowTextW(self.handle, title, len(title))
        if self.title_fragment not in title.value.casefold():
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
