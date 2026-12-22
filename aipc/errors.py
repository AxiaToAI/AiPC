"""Единый формат ошибок: {"ok": false, "reason": ..., "error": ..., "hint"?}.

reason — машинный код (denied, denied_timeout, not_found, bad_arg, error,
rate_limited, loop_guard, missing_dep, ...). hint — что делать дальше.
"""
from __future__ import annotations


def err(reason: str, error: str, hint: str = "") -> dict:
    d: dict = {"ok": False, "reason": reason, "error": error}
    if hint:
        d["hint"] = hint
    return d


def denied(error: str, hint: str = "") -> dict:
    """Короткий конструктор запретов: reason=denied."""
    return err("denied", error, hint)


def unexpected_error(exc: Exception) -> dict:
    """Map unexpected backend failures without exposing arguments, paths or stack traces."""
    if isinstance(exc, PermissionError):
        return err("denied", "The operating system did not permit the operation.")
    if isinstance(exc, FileNotFoundError):
        return err("not_found", "The requested resource could not be found.")
    if isinstance(exc, TimeoutError):
        return err("timeout", "The operation timed out.", "Check the current state before retrying.")
    if isinstance(exc, ImportError):
        return err("missing_dep", "A required local component is unavailable.", "Run local diagnostics.")
    if isinstance(exc, OSError):
        return err("unavailable", "The operating system reported that the resource is unavailable.")
    return err("error", "The operation did not complete successfully.",
               "Check the current state before retrying; do not repeat actions blindly.")
