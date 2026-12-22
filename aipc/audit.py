"""Аудит каждого вызова tool. С ротацией чтобы лог не рос бесконечно."""
from __future__ import annotations

import json
import re
from collections import deque
from .config import config_dir

MAX_LOG_BYTES = 2 * 1024 * 1024

# Паттерны секретов для маскирования в логах и ответах (этап 1.4).
# Узкие (известные префиксы), чтобы не портить обычные тексты.
_MASK_RULES = [
    # Приватные ключи целиком, включая тело.
    (re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"
                r"[\s\S]*?-----END (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
     "[PRIVATE KEY REDACTED]"),
    (re.compile(r"\b(hf_|kaggle_)[A-Za-z0-9_-]+"), r"\1***"),
    (re.compile(r"(?i)\b(Bearer|Basic) [A-Za-z0-9_.+/=-]+"), r"\1 ***"),
    (re.compile(r"""(?i)(["'](?:password|passwd|secret|token|api[_-]?key|authorization)["']\s*:\s*)["'][^"'\r\n]+["']"""), r"\1'***'"),
    (re.compile(r"\b(ghp_|gho_|github_pat_)[A-Za-z0-9_]+"), r"\1***"),
    (re.compile(r"\bsk-(?:ant|proj)-[A-Za-z0-9\-_]+"), "sk-***"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AKIA***"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]+\b"), "xox***"),
    # Пароль в URL: https://user:PASS@host
    (re.compile(r"(https?://)([^:/\s]+):([^@\s]+)@"), r"\1\2:***@"),
    # password=..., "secret": "..." — маскируем значение.
    (re.compile(r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|auth[_-]?token)\b"
                r"\s*[:=]\s*['\"]?([^\s'\",}\]]+)"), r"\1=***"),
]


def mask_secrets(text: str) -> str:
    """Заменить секреты в тексте на *** (для логов и ответов модели)."""
    try:
        out = str(text)
        for rx, repl in _MASK_RULES:
            out = rx.sub(repl, out)
        return out
    except Exception:
        return "[redacted]"


def _rotate(p) -> None:
    try:
        # A single fresh stat rather than exists() followed by a duplicate stat.
        if p.stat().st_size > MAX_LOG_BYTES:
            bak = p.with_suffix(".log.bak")
            if bak.exists():
                bak.unlink()
            p.rename(bak)
    except Exception:
        pass


def _tail_records(n: int, max_bytes: int) -> list[dict]:
    """One read/parse pass. Keep the last capped set of valid JSON records only.

    Sanitize each returned record with the existing public-field allowlist; no
    actor-supplied payload or legacy args/notes are retained by the caller.
    """
    try:
        p = config_dir() / "audit.log"
        with p.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            tail = f.read().decode("utf-8", errors="replace")
        records = deque(maxlen=max(1, min(int(n), 1000)))
        for line in tail.splitlines():
            try:
                event = json.loads(line)
                if isinstance(event, dict) and "tool" in event:
                    # Drop legacy raw arguments and notes before retention.
                    records.append(_public_event(event))
            except (TypeError, ValueError):
                continue
        return list(records)
    except Exception:
        return []


def tail_log(n: int = 20, max_bytes: int = 65536) -> list[str]:
    """Public sanitized JSON lines (same external format)."""
    return [json.dumps(event, ensure_ascii=False) for event in _tail_records(n, max_bytes)]


def tail_events(n: int = 50, since: str = "", tool: str = "") -> list[dict]:
    """Filter sanitized records directly instead of encode/decode round trips."""
    out = []
    for ev in _tail_records(max(1, n * 3), 256 * 1024):
        if tool and ev.get("tool") != tool:
            continue
        if since and str(ev.get("ts", "")) < since:
            continue
        out.append(ev)
    return out[-max(1, n):]


_PUBLIC_TOOL = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,79}")
_PUBLIC_DECISION = re.compile(r"allow-timed:[0-9]{1,4}m")
_PUBLIC_TS = re.compile(r"[0-9T:Z.+-]{10,40}")
_PUBLIC_DECISIONS = frozenset({"auto-allow", "allow-once", "confirm-timeout", "human-deny",
                               "panic-deny", "rate-deny", "loop-deny", "mode-deny", "policy-deny"})


def _public_event(event: dict) -> dict:
    """Audit the action, not the payload. Omit opaque legacy args and free-text notes."""
    tool = event.get("tool")
    if not isinstance(tool, str) or not _PUBLIC_TOOL.fullmatch(tool):
        tool = "unknown"
    decision = event.get("decision")
    if not isinstance(decision, str) or (decision not in _PUBLIC_DECISIONS
            and not _PUBLIC_DECISION.fullmatch(decision)):
        decision = ""
    mode = event.get("mode")
    ts = event.get("ts")
    if not isinstance(ts, str) or not _PUBLIC_TS.fullmatch(ts):
        ts = ""
    return {"ts": ts, "tool": tool, "ok": event.get("ok") is True,
            "decision": decision, "mode": mode if mode in ("read-only", "ask", "auto") else "",
            "args": "[omitted]", "note": ""}


def log_event(tool: str, params: dict, ok: bool = True, note: str = "",
              mode: str = "", decision: str = "") -> None:
    """Структурированный JSON-lines: ts, tool, args (замаскированные),
    mode, decision, ok, note."""
    import json

    try:
        from .policy import load_mode

        cur_mode = mode or load_mode()
    except Exception:
        cur_mode = mode or "ask"
    try:
        p = config_dir() / "audit.log"
        _rotate(p)
        import datetime as _dt

        ev = _public_event({"ts": _dt.datetime.now().isoformat(timespec="seconds"),
                           "tool": tool, "mode": cur_mode, "decision": decision, "ok": bool(ok)})
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except Exception:
        pass
