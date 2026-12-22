"""One-shot, local-operator-approved window observation. No background service.

The MCP wrapper must emit selected frames as native image blocks, not JSON.
There is deliberately no unattended mode, arbitrary HWND, desktop fallback,
recording, microphone, or network transport in this module.
"""
from __future__ import annotations

import base64
import contextlib
import inspect
import io
import math
from operator import mul
import sys
import threading
import time
import unicodedata
from dataclasses import dataclass

_LOCK = threading.Lock()
_LAST_END = float("-inf")
_LIMITS = {"duration_ms": (100, 2000), "target_fps": (1, 120),
           "max_frames": (1, 3), "max_edge": (128, 768)}
_MAX_PIXELS = 4096 * 2160
_HINT = "Choose a non-sensitive window you own. No frames were shared."


_RGB_LEVELS = tuple(range(256)) * 3


class _Stop(Exception):
    """Only these fixed codes cross the host boundary; no titles or pixels."""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def review_in_progress() -> bool:
    """Host integration can block concurrent input while a human reviews a burst."""
    return _LOCK.locked()


def _display_title(title: str) -> str:
    # Titles are untrusted app-controlled strings, not extra dialog instructions.
    clean = "".join(c if not unicodedata.category(c).startswith("C") else " " for c in title)
    return " ".join(clean.split())[:120]


def _err(code, message=_HINT):
    return {"ok": False, "reason": code, "error": message}


def _has_window_backend():
    try:
        from PIL import ImageGrab
        import tkinter  # noqa: F401; local confirmation is mandatory
        return "window" in inspect.signature(ImageGrab.grab).parameters
    except (ImportError, ValueError, TypeError):
        return False


def vision_caps() -> dict:
    """Static capabilities; does not open a window or examine the desktop."""
    windows = sys.platform == "win32"
    return {"ok": True, "backend": "windows-foreground-client",
            "backend_installed": windows and _has_window_backend(),
            "interactive_desktop_required": True, "limits": dict(_LIMITS),
            "local_selection": "F8 on chosen foreground window",
            "stop": "Escape or AiPC panic; focus change discards all frames",
            "share": "local selection, one-time consent, then local keyframe review",
            "continuous_video": False, "audio": False, "disk_recording": False,
            "model_fps": None}


def _validate(**values):
    for name, val in values.items():
        lo, hi = _LIMITS[name]
        if type(val) is not int or not lo <= val <= hi:
            raise _Stop("bad_arg")


@dataclass
class _Frame:
    image: object
    t_ms: int
    score: float


def _observe(read, check, duration_ms, target_fps, max_frames, max_edge,
             clock=time.monotonic, sleep=time.sleep):
    """Capture scheduler. 'check' must throw on loss of scope or cancellation.

    Only previews of selected frames survive this call. No unbounded queue and
    no catch-up burst if the backend misses its deadline. Deadline includes
    local processing; consent dialogs and final JPEG serialization are excluded.
    """
    from PIL import Image, ImageChops

    start = clock()
    end = start + duration_ms / 1000
    period = 1.0 / target_fps
    last_sig = previous_grid = None  # strictly local to this consented burst
    samples = changes = 0
    first = middle = latest = None
    next_at = start
    budget = math.ceil(duration_ms * target_fps / 1000)

    def compact(frame):
        # Do expensive filtering only when selecting a preview, not on all
        # 120 candidate samples per second.
        # Two-stage anti-aliased shrink for 1080p/4K windows. Skip the
        # thumbnail call on an already finalized image or a small source.
        if max(frame.image.size) > max_edge:
            frame.image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS, reducing_gap=1.5)
        if frame.image.mode != "RGB":
            frame.image = frame.image.convert("RGB")
        return frame

    while samples < budget:
        check()
        now = clock()
        if now >= end:
            break
        if next_at > now:
            sleep(min(next_at - now, end - now, 0.025))
            continue
        img = read()
        check()  # a focus change while the native capture runs invalidates ALL data
        stamp = clock()
        if stamp >= end:
            break
        if img.width < 1 or img.height < 1 or img.width * img.height > _MAX_PIXELS:
            raise _Stop("unsupported_window")
        samples += 1
        # A small RGB fingerprint preserves colour transitions. Comparing to the
        # previous accepted change catches cumulative, slow-moving changes too.
        # A uniform 192x128 grid (16 samples/tile) avoids filtering millions
        # of pixels just to decide whether to retain a frame.
        grid = img.resize((192, 128), Image.Resampling.NEAREST)
        grid_bytes = (grid.mode, grid.tobytes())
        changed = False
        if previous_grid != grid_bytes:
            previous_grid = grid_bytes
            sig = grid.resize((48, 32), Image.Resampling.BOX)
            if sig.mode != "RGB":
                sig = sig.convert("RGB")
            if last_sig is None:
                score = 0.0
                changed = True
            else:
                # A single histogram provides the exact absolute RGB channel
                # sum and the local-change count. No second ImageStat pass.
                hist = ImageChops.difference(sig, last_sig).histogram()
                score = sum(map(mul, _RGB_LEVELS, hist)) / (48 * 32 * 3)
                changed = score >= 1.8 or sum(
                    sum(hist[i + 45:i + 256]) for i in (0, 256, 512)
                ) >= 12
        if changed:
            changes += 1
            last_sig = sig
            frame = _Frame(img, round((stamp - start) * 1000), score)
            if max_frames == 1:
                # Only the last change can win: don't downscale and retain
                # an entire first frame that will be discarded.
                first = frame
            elif first is None:
                first = compact(frame)
            elif max_frames == 3 and latest is not None and latest is not first:
                if middle is None or latest.score > middle.score:
                    # The strongest interior change can be replaced many
                    # times. Defer resizing small candidates (<=8 MiB at
                    # PIL's 4 bytes/pixel); compact larger ones immediately.
                    w, h = latest.image.size
                    middle = latest if w * h <= 2_097_152 else compact(latest)
            latest = frame
        # In a static scene, give up the unused full-size source before read()
        # allocates the next one. Selected candidates own their own references.
        # This is deliberately per-burst: no identity/consent/content cache.
        del img
        # Skip missed deadlines, do not manufacture samples or compress time.
        next_at = start + max(samples, math.ceil((clock() - start) / period)) * period
        if next_at <= stamp:
            next_at = stamp + period
    # Keep cancellation responsive during a final partial sample interval.
    while clock() < end:
        check()
        sleep(max(0.0, min(end - clock(), 0.025)))
    check()
    elapsed = max(clock() - start, 1e-9)
    if first is None:
        raise _Stop("no_frames")
    chosen = [latest] if max_frames == 1 else (
        [first, middle, latest] if max_frames == 3 else [first, latest])
    out = []
    for frame in chosen:
        if frame is not None and all(x is not frame for x in out):
            out.append(compact(frame))
    return out, {"target_fps": target_fps, "sampled_frames": samples,
                 "change_candidates": changes, "selected_frames": len(out),
                 "capture_elapsed_ms": round(elapsed * 1000, 2),
                 "measured_local_fps": round(samples / elapsed, 2), "model_fps": None}


def _dialog(title, body, accept, cancel_check, previews=()):
    """Visible local dialog; close/Escape/timeout are denial. No remembered yes."""
    import tkinter as tk
    from PIL import ImageTk

    root = tk.Tk()
    approved = False
    def allow():
        nonlocal approved
        approved = True
        root.quit()
    try:
        root.title(title)
        root.attributes("-topmost", True)
        root.resizable(False, False)
        tk.Label(root, text=body, wraplength=560, justify="left",
                 padx=16, pady=12).pack(anchor="w")
        refs = []
        if previews:
            # One at a time, actual size within the output budget. Every frame
            # must be visited before release. Nothing is written to a temp file.
            from PIL import Image
            display = tk.Label(root)
            display.pack()
            buttons = tk.Frame(root)
            buttons.pack()
            i = 0
            def show():
                curr = previews[i].image
                screen_box = (max(64, root.winfo_screenwidth()-120),
                              max(64, root.winfo_screenheight()-250))
                if curr.width > screen_box[0] or curr.height > screen_box[1]:
                    curr = curr.copy()
                    curr.thumbnail(screen_box, Image.Resampling.LANCZOS)
                refs[:] = [ImageTk.PhotoImage(curr, master=root)]
                display.configure(image=refs[0])
                count.configure(text=f"{i+1} / {len(previews)}")
                back.configure(state="normal" if i else "disabled")
                more.configure(state="normal" if i+1 < len(previews) else "disabled")
                if i+1 == len(previews):
                    yes.configure(state="normal")
            def move(delta):
                nonlocal i
                i = max(0, min(len(previews)-1, i+delta))
                show()
            back = tk.Button(buttons, text="Previous", command=lambda: move(-1))
            back.pack(side="left")
            count = tk.Label(buttons)
            count.pack(side="left")
            more = tk.Button(buttons, text="Next", command=lambda: move(1))
            more.pack(side="left")
        row = tk.Frame(root, padx=10, pady=12)
        row.pack(anchor="e")
        no = tk.Button(row, text="Cancel", command=root.quit)
        no.pack(side="left", padx=6)
        yes = tk.Button(row, text=accept, command=allow)
        yes.pack(side="left")
        if previews:
            yes.configure(state="disabled")
            show()
        expires = time.monotonic() + 40
        def tick():
            try:
                stop = cancel_check()
            except Exception:
                stop = True
            if stop or time.monotonic() >= expires:
                root.quit()
            else:
                root.after(100, tick)
        root.bind("<Escape>", lambda _e: root.quit())
        root.protocol("WM_DELETE_WINDOW", root.quit)
        no.focus_set()
        root.after(0, tick)
        root.mainloop()
    finally:
        root.destroy()
    if not approved or cancel_check():
        raise _Stop("cancelled")


class _Windows:
    """Single visible HWND; explicitly reject desktop, minimized and excluded windows."""
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        self.api = c.WinDLL("user32", use_last_error=True)
        for name, ret, args in (
            ("GetForegroundWindow", w.HWND, []),
            ("GetShellWindow", w.HWND, []),
            ("GetDesktopWindow", w.HWND, []),
            ("GetWindowTextW", c.c_int, [w.HWND, w.LPWSTR, c.c_int]),
            ("GetClassNameW", c.c_int, [w.HWND, w.LPWSTR, c.c_int]),
            ("GetWindowThreadProcessId", w.DWORD, [w.HWND, c.POINTER(w.DWORD)]),
            ("GetClientRect", w.BOOL, [w.HWND, c.POINTER(w.RECT)]),
            ("GetWindowDisplayAffinity", w.BOOL, [w.HWND, c.POINTER(w.DWORD)]),
            ("IsWindowVisible", w.BOOL, [w.HWND]),
            ("IsIconic", w.BOOL, [w.HWND]),
            ("GetAsyncKeyState", c.c_short, [c.c_int]),
            ("CreateWindowExW", w.HWND, [w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,
                c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,w.HMENU,w.HINSTANCE,c.c_void_p]),
            ("ShowWindow", w.BOOL, [w.HWND,c.c_int]),
            ("UpdateWindow", w.BOOL, [w.HWND]),
            ("DestroyWindow", w.BOOL, [w.HWND]),
        ):
            fn = getattr(self.api, name)
            fn.restype, fn.argtypes = ret, args

    def key(self, vk):
        return bool(self.api.GetAsyncKeyState(vk) & 0x8000)

    @contextlib.contextmanager
    def banner(self, text):
        # Non-activating top-level status banner, not a child of the target.
        # Fail closed if there is no visible indicator.
        hud = self.api.CreateWindowExW(0x08000000|0x00000080|0x00000008,
            "STATIC", text, 0x80000000|0x00800000|0x00000200|0x1,
            12, 12, 550, 36, None, None, None, None)
        if not hud:
            raise _Stop("indicator_unavailable")
        try:
            self.api.ShowWindow(hud, 4)
            self.api.UpdateWindow(hud)
            if not self.api.IsWindowVisible(hud):
                raise _Stop("indicator_unavailable")
            yield
        finally:
            self.api.DestroyWindow(hud)

    def state(self):
        c, api = self.c, self.api
        hwnd = api.GetForegroundWindow()
        if (not hwnd or hwnd in (api.GetShellWindow(), api.GetDesktopWindow())
                or not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd)):
            raise _Stop("unsupported_window")
        title, cls = c.create_unicode_buffer(512), c.create_unicode_buffer(256)
        if not (0 < api.GetWindowTextW(hwnd, title, len(title)) < len(title)-1
                and api.GetClassNameW(hwnd, cls, len(cls))):
            raise _Stop("unsupported_window")
        if (title.value.startswith("AiPC |")
                or cls.value in ("Progman","WorkerW","Shell_TrayWnd","Shell_SecondaryTrayWnd")):
            raise _Stop("unsupported_window")
        pid = self.w.DWORD()
        if not api.GetWindowThreadProcessId(hwnd, c.byref(pid)):
            raise _Stop("unsupported_window")
        affinity = self.w.DWORD()
        if api.GetWindowDisplayAffinity(hwnd, c.byref(affinity)) and affinity.value:
            raise _Stop("protected_window")
        rect = self.w.RECT()
        if not api.GetClientRect(hwnd, c.byref(rect)):
            raise _Stop("unsupported_window")
        width, height = rect.right-rect.left, rect.bottom-rect.top
        if min(width,height)<1 or width*height>_MAX_PIXELS:
            raise _Stop("unsupported_window")
        return hwnd, pid.value, title.value

    def select(self, cancelled):
        deadline = time.monotonic() + 20
        previous = self.key(0x77)
        with self.banner("AiPC   |   Focus your own window and press F8 to select it. Esc cancels."):
            while time.monotonic() < deadline:
                if cancelled():
                    raise _Stop("cancelled")
                pressed = self.key(0x77)
                if pressed and not previous:
                    return self.state()
                previous = pressed
                time.sleep(0.012)
        raise _Stop("selection_timeout")


def observe_foreground(duration_ms: int = 600, target_fps: int = 60,
                       max_frames: int = 2, max_edge: int = 640) -> dict:
    """Ask the local operator to select and inspect a one-off foreground-window burst."""
    global _LAST_END
    try:
        _validate(duration_ms=duration_ms,target_fps=target_fps,max_frames=max_frames,max_edge=max_edge)
    except _Stop:
        return _err("bad_arg", f"Use integer values within {_LIMITS}.")
    if sys.platform != "win32":
        return _err("unsupported_platform", "Interactive Windows is required; no desktop fallback.")
    if not _has_window_backend():
        return _err("missing_dep", "This tool requires Tk and Pillow with HWND capture (11.2.1+).")
    if not _LOCK.acquire(blocking=False):
        return _err("busy", "Another local window review is in progress.")
    try:
        if time.monotonic() - _LAST_END < 4:
            raise _Stop("cooldown")
        from . import panic
        from .policy import window_is_sensitive
        from PIL import ImageGrab
        win = _Windows()
        def cancelled():
            return panic.is_set() or win.key(0x1b)
        if cancelled():
            raise _Stop("cancelled")
        target = win.select(cancelled)
        hwnd, _, title = target
        if window_is_sensitive(title):
            raise _Stop("sensitive_window")
        _dialog("AiPC | One-time window observation",
                f'Selected window: «{_display_title(title)}»\n\nCapture its visible content for up to {duration_ms/1000:g} s. '
                f'You will review up to {max_frames} images before sharing with the connected model. '
                'Only share your own content, with no passwords, private messages or calls. '
                'No microphone, video file, or automatic sharing. Esc cancels.',
                "Capture once", cancelled)
        # Give Windows time to restore the previous foreground after the dialog.
        # Never change focus programmatically, never select a replacement HWND.
        until = time.monotonic() + 1
        while win.api.GetForegroundWindow() != hwnd and time.monotonic() < until:
            if cancelled():
                raise _Stop("cancelled")
            time.sleep(0.015)
        def guard():
            if cancelled():
                raise _Stop("cancelled")
            if win.state() != target:
                raise _Stop("window_changed")
        with win.banner("AiPC   |   Observing the selected window only. Press Esc to discard."):
            frames, stats = _observe(lambda: ImageGrab.grab(window=hwnd), guard,
                duration_ms,target_fps,max_frames,max_edge)
        if window_is_sensitive(title):
            raise _Stop("sensitive_window")
        _dialog("AiPC | Review before sharing",
                "Only the images below will go to the connected client/model. "
                "Check every frame. Cancel if any content should stay private.",
                "Share reviewed frames", cancelled, frames)
        if cancelled() or window_is_sensitive(title):
            raise _Stop("cancelled")
        encoded = []
        for f in frames:
            buf = io.BytesIO()
            f.image.save(buf, "JPEG", quality=76, optimize=False)
            raw = buf.getvalue()
            encoded.append({"t_ms": f.t_ms, "width": f.image.width, "height": f.image.height,
                            "bytes": len(raw), "image_b64": base64.b64encode(raw).decode("ascii")})
        if cancelled():
            raise _Stop("cancelled")
        return {"ok": True, "untrusted": True, "source": "screen",
                "frames": encoded, "stats": stats}
    except _Stop as exc:
        return _err(exc.code)
    except (ImportError, OSError, RuntimeError, ValueError):
        return _err("capture_unavailable", "Could not safely capture this window. No frames shared.")
    except Exception:
        return _err("capture_unavailable", "Window or local review unavailable. No frames shared.")
    finally:
        _LAST_END = time.monotonic()
        _LOCK.release()
