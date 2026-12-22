"""Small, read-only diagnostics: no process inspection, hostnames, raw config, I/O probes or network."""
from __future__ import annotations

import math
import os
import re
import struct
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version

from . import __version__
from .config import peek_config


def _ok(**v) -> dict:
    return {"ok": True, **v}


def _bad(message: str) -> dict:
    return {"ok": False, "reason": "invalid_argument", "error": message}


def _int(value, minimum: int, maximum: int, fallback: int) -> int:
    if isinstance(value, bool):
        return fallback
    try:
        return min(maximum, max(minimum, int(value)))
    except (ValueError, TypeError, OverflowError):
        return fallback


def diag_release() -> dict:
    """Identify the installed AiPC release and the diagnostics schema."""
    return _ok(application="AiPC", version=__version__, schema=1)


def diag_runtime() -> dict:
    """Identify Python compatibility, pointer width and endianness; omit paths and host identity."""
    return _ok(python=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
               implementation=sys.implementation.name, bits=8*struct.calcsize("P"),
               endian=sys.byteorder, os=sys.platform)


def diag_dependencies(group: str = "core") -> dict:
    """Check installed distribution versions in a fixed dependency group, without importing them."""
    groups = {"core": ("mcp", "pyyaml", "rich"), "vision": ("mss", "pillow"),
              "desktop": ("pyautogui", "psutil"), "windows": ("pygetwindow", "uiautomation", "pyaudiowpatch")}
    if not isinstance(group, str) or group not in groups:
        return _bad("Choose core, vision, desktop or windows.")
    result = {}
    for package in groups[group]:
        try:
            candidate = version(package)
            result[package] = candidate if re.fullmatch(r"[a-zA-Z0-9.!+_-]{1,60}", candidate) else "installed"
        except PackageNotFoundError:
            result[package] = None
    return _ok(group=group, versions=result)


def diag_permissions() -> dict:
    """Summarize mode, shell confirmation policy and number of custom allowlist rules, not their content."""
    cfg = peek_config()
    mode = cfg["mode"]
    rules = cfg["safety"].get("cmd_allowlist")
    return _ok(mode=mode, shell_policy="allowlist" if cfg["safety"].get("run_cmd_policy") == "allowlist" else "deny",
               allowlist_entries=len(rules) if isinstance(rules, list) else 0)


def diag_approval_deadlines() -> dict:
    """Show the configured approval timeout and default temporary grant duration."""
    sc = peek_config()["safety"]
    return _ok(timeout_seconds=_int(sc.get("confirm_timeout"), 10, 600, 120),
               default_grant_minutes=_int(sc.get("allow_minutes"), 1, 120, 10))


def diag_call_limits() -> dict:
    """Show call-rate and repeated-call ceilings, without touching live counters."""
    sc = peek_config()["safety"]
    return _ok(calls_per_minute=_int(sc.get("max_calls_per_min"), 1, 10000, 120),
               repeated_call_cutoff=_int(sc.get("loop_repeat"), 2, 100, 10))


def diag_untrusted_policy() -> dict:
    """Show whether the untrusted-result guard is enabled and its history window."""
    sc = peek_config()["safety"]
    return _ok(guard_enabled=bool(sc.get("taint_guard", True)),
               last_n_results=_int(sc.get("taint_window"), 1, 20, 10))


def diag_workspace_status() -> dict:
    """Report whether a workspace was configured, without displaying or traversing its path."""
    return _ok(path_provided=bool(os.environ.get("AIPC_WORKSPACE_DIR", "").strip()),
               path_disclosed=False, validated=False)


def diag_timestamp(unix_seconds: int) -> dict:
    """Convert a Unix timestamp to UTC ISO 8601, without using the local time zone."""
    if type(unix_seconds) is not int or not 0 <= unix_seconds <= 4102444799:
        return _bad("Use a whole Unix timestamp from 1970 through 2099.")
    return _ok(utc=datetime.fromtimestamp(unix_seconds, timezone.utc).isoformat().replace("+00:00", "Z"))


def diag_clock() -> dict:
    """Check which clock and resolution are available for measuring capture timings."""
    info = time.get_clock_info("perf_counter")
    return _ok(monotonic=info.monotonic, adjustable=info.adjustable,
               resolution_ns=max(1, math.ceil(info.resolution * 1_000_000_000)))


def _size_ok(x: int) -> bool:
    return type(x) is int and 1 <= x <= 32768


def diag_raw_frame_size(width: int, height: int, channels: int = 4) -> dict:
    """Estimate uncompressed bytes per tightly packed frame; does not capture an image."""
    if not (_size_ok(width) and _size_ok(height) and type(channels) is int and channels in (1, 3, 4)):
        return _bad("Width/height 1–32768; channels 1, 3 or 4.")
    return _ok(bytes_per_frame=width*height*channels, includes_padding=False)


def diag_viewport_fit(width: int, height: int, max_width: int, max_height: int) -> dict:
    """Fit a frame to a bounding box without stretching or upscaling."""
    if not all(_size_ok(v) for v in (width, height, max_width, max_height)):
        return _bad("All dimensions must be whole numbers from 1 through 32768.")
    k = min(1.0, max_width/width, max_height/height)
    return _ok(width=max(1, int(width*k)), height=max(1, int(height*k)), upscaled=False)


def diag_frame_interval(fps: float) -> dict:
    """Convert a target frame rate into a processing time budget; not measured FPS."""
    if type(fps) not in (int, float) or not 0.1 <= fps <= 1000:
        return _bad("Target FPS must be between 0.1 and 1000.")
    return _ok(target_fps=fps, milliseconds_per_frame=round(1000/fps, 4), measured=False)


def diag_transfer_budget(frame_bytes: int, frames_per_second: float) -> dict:
    """Estimate payload bandwidth and a one-minute volume; excludes protocol overhead."""
    if type(frame_bytes) is not int or not 0 <= frame_bytes <= 2**30:
        return _bad("Use a frame payload from 0 to 1 GiB.")
    if type(frames_per_second) not in (int, float) or not 0 < frames_per_second <= 1000:
        return _bad("Frames per second must be greater than zero and at most 1000.")
    rate = frame_bytes * frames_per_second
    return _ok(bytes_per_second=round(rate), mebibytes_per_minute=round(rate*60/2**20, 4))


def diag_context_budget(context_tokens: int, input_tokens: int, reserve_output: int = 1024) -> dict:
    """Check caller-supplied token counts against a context window. No text is sent or tokenized."""
    if not all(type(v) is int and 0 <= v <= 100_000_000
               for v in (context_tokens, input_tokens, reserve_output)) or not context_tokens:
        return _bad("Use nonnegative token counts and a positive context size (max 100M).")
    left = context_tokens - input_tokens - reserve_output
    return _ok(fits=left >= 0, spare_tokens=max(0, left), over_by_tokens=max(0, -left))


TOOLS = (diag_release, diag_runtime, diag_dependencies, diag_permissions,
         diag_approval_deadlines, diag_call_limits, diag_untrusted_policy,
         diag_workspace_status, diag_timestamp, diag_clock, diag_raw_frame_size,
         diag_viewport_fit, diag_frame_interval, diag_transfer_budget, diag_context_budget)
