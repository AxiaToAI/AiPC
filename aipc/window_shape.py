"""Window-local geometry, not an MCP or WebView method. No renderer input.

Use compositor rounding when the OS accepts it; on older/unsupported Windows
apply a DPI-aware native window region. No simulated white corner pixels.
"""
import ctypes
import os
import sys
from ctypes import wintypes


class _System:
    def __init__(self):
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        self.dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        h = wintypes.HANDLE
        def fn(lib, name, args, rest):
            value = getattr(lib, name)
            value.argtypes = args
            value.restype = rest
            return value
        self.process = fn(self.user, "GetWindowThreadProcessId", [h, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD)
        self.ancestor = fn(self.user, "GetAncestor", [h, wintypes.UINT], h)
        self.bounds = fn(self.user, "GetWindowRect", [h, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL)
        self.dpi_fn = None
        if hasattr(self.user, "GetDpiForWindow"):
            self.dpi_fn = fn(self.user, "GetDpiForWindow", [h], wintypes.UINT)
        self.comp = fn(self.dwm, "DwmIsCompositionEnabled", [ctypes.POINTER(wintypes.BOOL)], ctypes.c_long)
        self.hint = fn(self.dwm, "DwmSetWindowAttribute", [h, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD], ctypes.c_long)
        self.make = fn(self.gdi, "CreateRoundRectRgn", [ctypes.c_int]*6, h)
        self.set = fn(self.user, "SetWindowRgn", [h, h, wintypes.BOOL], ctypes.c_int)
        self.drop = fn(self.gdi, "DeleteObject", [h], wintypes.BOOL)

    def owned(self, hwnd):
        pid = wintypes.DWORD()
        return bool(self.process(hwnd, ctypes.byref(pid)) and pid.value == os.getpid() and self.ancestor(hwnd, 2) == hwnd)

    def geometry(self, hwnd):
        r = wintypes.RECT()
        if not self.bounds(hwnd, ctypes.byref(r)):
            return None
        return r.right-r.left, r.bottom-r.top, ((self.dpi_fn(hwnd) or 96) if self.dpi_fn else 96)

    def prefer_system(self, hwnd, rectangular):
        on = wintypes.BOOL()
        if self.comp(ctypes.byref(on)) != 0 or not on.value:
            return False
        pref = ctypes.c_int(1 if rectangular else 2)  # DWMWCP_DONOTROUND / ROUND
        return self.hint(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref)) == 0

    def region(self, hwnd, geometry):
        if geometry is None:
            return bool(self.set(hwnd, None, True))
        w, h, dpi = geometry
        if not (1 < w <= 32768 and 1 < h <= 32768):
            return False
        diameter = max(2, min(w, h, round(24 * max(48, min(dpi, 768)) / 96)))
        rgn = self.make(0, 0, w+1, h+1, diameter, diameter)
        if not rgn:
            return False
        if self.set(hwnd, rgn, True):
            return True  # successful SetWindowRgn transfers ownership to Windows
        self.drop(rgn)
        return False


class _Corners:
    def __init__(self, api):
        self.api = api
        self.hwnd = None
        self.mode = None
        self.last = None
        self.has_region = False
        self.busy = False

    def change(self, hwnd, state, fullscreen=False):
        if self.busy or not hwnd or state == "Minimized" or not self.api.owned(hwnd):
            return
        self.busy = True
        try:
            if hwnd != self.hwnd:
                self.hwnd, self.mode, self.last, self.has_region = hwnd, None, None, False
            flat = state == "Maximized" or fullscreen
            key = ("dwm", bool(flat))
            if self.mode != "region" and self.last != key:
                if self.api.prefer_system(hwnd, flat):
                    self.mode, self.last = "dwm", key
                    return
                self.mode, self.last = "region", None
            if self.mode == "dwm":
                return
            if flat:
                if not self.has_region or self.api.region(hwnd, None):
                    self.has_region, self.last = False, ("flat",)
                return
            dims = self.api.geometry(hwnd)
            if dims and self.last != dims and self.api.region(hwnd, dims):
                self.has_region, self.last = True, dims
        finally:
            self.busy = False


def install(form):
    """Attach only to the WinForms instance owned by this app, on its UI thread."""
    if sys.platform != "win32" or not getattr(form, "IsHandleCreated", False):
        return None
    try:
        behavior = _Corners(_System())
        def refresh(*_):
            if form.IsDisposed or not form.IsHandleCreated:
                return
            try:
                behavior.change(int(form.Handle.ToInt64()), str(form.WindowState).rsplit(".", 1)[-1],
                                bool(getattr(form, "is_fullscreen", False)))
            except (OSError, ValueError, AttributeError, RuntimeError):
                return  # cosmetic failure must not change bridge policy or shutdown
        form.Resize += refresh
        form.HandleCreated += refresh
        if hasattr(form, "DpiChanged"):
            form.DpiChanged += refresh
        refresh()
        return behavior, refresh
    except (OSError, ValueError, AttributeError, TypeError, RuntimeError):
        return None
