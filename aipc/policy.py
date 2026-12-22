"""Политика безопасности: режимы ask/auto/read-only, deny-листы,
классификация рисков и серверные подтверждения (этап 1.1)."""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
import threading
import time as _time
from fnmatch import fnmatch, translate
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from collections.abc import Mapping
from .config import config_dir, load_config

# Разделители цепочек команд: каждая часть проверяется отдельно.
_CHAIN_SPLIT = re.compile(r"&&|\|\||[;&|\n]")
# $env:NAME в PowerShell (регистр не важен).
_ENV_PWSH = re.compile(r"\$env:([A-Za-z_][\w]*)")
# Подсказки «секретного» имени переменной (общие с sysinfo.env_get).
SECRET_NAME_HINTS = ("key", "token", "secret", "password", "passwd", "pwd",
                     "auth", "credential")

# Кандидаты в пути внутри команды: C:\..., \\host\..., ~/...
_PATH_TOKEN = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\[^\s\"']+|~[\\/])[^\s\"'\],;)]*")
# Файловые глаголы целыми словами (\b): сабстринги давали ложные срабатывания
# на именах каталогов (`computing` содержит `cat`, `tools` — нет, но риск был).
_FILE_VERBS = (r"type|cat|gc|get-content|more|less|head|tail|strings|copy|cp"
               r"|xcopy|robocopy|move|mv|ren|del|erase|rm|remove-item|dir|ls"
               r"|gci|get-childitem|set-content|out-file|tee"
               r"|readalltext|readallbytes|downloadfile|downloadstring")
_FILE_HINT = re.compile(r"\b(?:" + _FILE_VERBS + r")\b|>")

# Паттерны приватных ключей/сертификатов: для opt-in safety.allow_ssh_keys
# (сравнение по нормализованной форме с прямыми слэшами).
SSH_KEY_PATTERNS = frozenset({
    "**/id_rsa", "**/id_ed25519", "**/*.pem", "**/*.pfx", "**/*.p12",
    "id_rsa", "id_ed25519", "*.pem", "*.pfx", "*.p12",
})

_ENV_REF = re.compile(r"\$env:([A-Za-z_][\w]*)|%([A-Za-z_][\w]*)%")


def is_secret_name(name: str) -> bool:
    """Имя похоже на секрет (значение в руки модели не даём)."""
    low = (name or "").strip().lower()
    return bool(low) and any(h in low for h in SECRET_NAME_HINTS)


def ssh_keys_allowed() -> bool:
    """Явный opt-in на чтение приватных ключей/сертификатов."""
    try:
        return bool(safety_cfg().get("allow_ssh_keys", False))
    except Exception:
        return False


def _expand_env(text: str) -> str:
    """Раскрыть %VAR% (expandvars), $env:VAR, ~ — чтобы обходы через
    переменные сверялись уже раскрытыми."""
    try:
        env_low = {k.lower(): v for k, v in os.environ.items()}

        def _pct(m):
            return env_low.get(m.group(1).lower(), m.group(0))

        text = re.sub(r"%([A-Za-z_][\w]*)%", _pct, text)
        text = os.path.expandvars(text)
        text = _ENV_PWSH.sub(lambda m: env_low.get(m.group(1).lower(), ""), text)
    except Exception:
        pass
    try:
        if text.startswith("~"):
            text = os.path.expanduser(text)
    except Exception:
        pass
    return text


def normalize_cmd(cmd: str) -> list[str]:
    """Команда -> список нормализованных сегментов.

    lower, разбиение цепочек && || & ; | на части СНАЧАЛА, потом в каждом
    сегменте: раскрытие переменных, снятие кавычек/^/тиков (де-обфускация),
    схлопывание пробелов. Порядок важен: иначе `;` внутри раскрытого %PATH%
    рвёт одну команду на «выполнения путей». Проверяется КАЖДЫЙ сегмент.
    """
    raw = str(cmd).lower()
    segs: list[str] = []
    for part in _CHAIN_SPLIT.split(raw):
        low = _expand_env(part)
        for ch in ("^", "`", '"', "'"):
            low = low.replace(ch, "")
        low = " ".join(low.split()).strip()
        if low:
            segs.append(low)
    return segs or [""]


def _seg_touches_files(seg: str) -> bool:
    """Сегмент работает с файлами: файловый глагол целым словом / редирект
    ИЛИ голое выполнение пути (`C:\\...\\cmd.exe` без глагола — это запуск)."""
    if _FILE_HINT.search(seg):
        return True
    return bool(re.match(r"(?:[A-Za-z]:[\\/]|\\\\|~[\\/])", seg))


def check_cmd_allowed(cmd: str) -> tuple[bool, str]:
    cfg = load_config()
    if cfg.get("mode") == "read-only":
        return False, "read-only режим: выполнение команд запрещено"
    deny = cfg.get("safety", {}).get("deny_cmd", [])
    # Ссылки на секреты окружения проверяем по СЫРОЙ команде: нормализация
    # раскрывает значения, и имя переменной уже не найти.
    raw_low = str(cmd).lower()
    for m in _ENV_REF.finditer(raw_low):
        var = m.group(1) or m.group(2) or ""
        if is_secret_name(var):
            return False, f"запрещено: чтение секрета окружения {var}"
    segs = normalize_cmd(cmd)
    for seg in segs:
        # Голый `set` / `set XXX` без `=` — дамп окружения (секреты).
        s = seg.strip()
        if s == "set" or (s.startswith("set ") and "=" not in s):
            return False, "запрещено: чтение окружения через set (секреты)"
        # `printenv` без аргументов — дамп всего окружения.
        if s == "printenv" or (s.startswith("printenv ") and
                               any(is_secret_name(w) for w in s.split()[1:])):
            return False, "запрещено: чтение окружения через printenv (секреты)"
        for d in deny:
            if str(d).lower() in seg:
                return False, f"запрещенная команда: {d}"
    # Пути внутри команды сверяем с deny_paths — но только если в сегменте есть
    # файловый глагол/редирект/чтение (.NET): голый `echo %PATH%` (в PATH есть
    # системные каталоги) блокировать нельзя — ложные срабатывания.
    # Закрывает `type ...\Login Data`, `Get-Content id_rsa` в обход fs_read.
    deny_paths = cfg.get("safety", {}).get("deny_paths", [])
    for seg in segs:
        if not _seg_touches_files(seg):
            continue
        for tok in _PATH_TOKEN.findall(seg):
            tok = tok.rstrip(".,:)")
            if not tok:
                continue
            ok, err = check_path_allowed(tok)
            if not ok:
                return False, f"запрещенный путь в команде: {err}"
        # Многокомпонентные паттерны (`**/Login Data**`, `C:\Windows\System32\*`)
        # ищем буквальным ядром — ловит пути с пробелами, которые рвут токены.
        # Однословные без пути (`id_rsa`, `*.pem`, `cookies`) пропускаем: их ловят
        # токены через basename, а подстрока дала бы ложные срабатывания.
        # Нормализация ОС-независимая (иначе на Linux не ловит Windows-пути).
        for pat in deny_paths:
            try:
                pnorm = str(pat).replace("\\", "/").lower()
                core = pnorm.replace("*", "").strip("/")
                if len(core) >= 6 and ("/" in core or " " in core) and core in seg:
                    return False, f"запрещенный путь в команде: {pat}"
            except Exception:
                continue
    return True, ""


def _policy_path() -> Path:
    return Path(os.environ.get("AIPC_HOME") or Path.home() / ".aipc").expanduser().resolve()


def _local_path(value: str) -> Path:
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise ValueError("Invalid local path.")
    if value.replace("\\", "/").count("/") > 128:
        raise ValueError("Path exceeds the depth limit.")
    if any(ord(c) < 32 for c in value) or value.replace("\\", "/").startswith("//"):
        raise ValueError("Only ordinary local paths are accepted.")
    if os.name == "nt":
        win = PureWindowsPath(value)
        if any(":" in c or c.rstrip(". ") != c or PureWindowsPath(c).is_reserved()
               for c in win.parts if c != win.anchor):
            raise ValueError("Unsupported Windows path.")
    return Path(value).expanduser()


@lru_cache(maxsize=32)
def _compiled_deny_patterns(patterns: tuple[str, ...], keys_ok: bool):
    full, basenames = [], []
    for pat in patterns:
        p = pat.replace("\\", "/").casefold()
        if not p or (keys_ok and p in SSH_KEY_PATTERNS):
            continue
        p = p.removesuffix("/**")
        rx = translate(os.path.normcase(p))
        full.append(rx)
        if "/" not in p:
            basenames.append(rx)
    # fnmatch uses normcase; applying that to candidates preserves Windows and POSIX behavior.
    return (re.compile("|".join(full)) if full else None,
            re.compile("|".join(basenames)) if basenames else None)


def _deny_path_pattern(value: str, patterns: list, keys_ok: bool) -> str:
    norm = value.replace("\\", "/").casefold().rstrip("/")
    parts = norm.split("/")
    candidates = ["/" + "/".join(parts[:n]).lstrip("/") for n in range(1, len(parts)+1)]
    full, base = _compiled_deny_patterns(tuple(str(x) for x in patterns), keys_ok)
    for item in candidates:
        if ((full and (full.match(os.path.normcase(item)) or
                       full.match(os.path.normcase(item.lstrip("/"))))) or
                (base and base.match(os.path.normcase(item.rsplit("/", 1)[-1])))):
            return "Path blocked by the local file policy."
    return ""


def check_path_allowed(path: str) -> tuple[bool, str]:
    """Apply deny patterns to both lexical and resolved paths; block policy state."""
    try:
        user_path = _local_path(path)
        # Foreign Windows paths can be checked lexically on POSIX without
        # asking the OS to resolve a Windows drive or contacting a remote host.
        real = user_path.resolve(strict=False)
        own = _policy_path()
        if real == own or own in real.parents:
            return False, "AiPC configuration, approvals and audit state are private."
        safety = load_config()["safety"]
        pats = safety["deny_paths"]
        if not isinstance(pats, list):
            return False, "Invalid local file policy."
        keys_ok = False  # Private authentication keys are never returned by MCP file tools.
        for spelling in (path, str(real)):
            reason = _deny_path_pattern(spelling, pats, keys_ok)
            if reason:
                return False, reason
        return True, ""
    except (ValueError, KeyError, TypeError, OSError, RuntimeError):
        return False, "Invalid or unavailable local path policy."


def resolve_workspace_path(root: str, relative: str, *, must_exist: bool = True) -> Path:
    """Resolve a local, human-selected workspace path. Never accept root from tool input.

    Refuses volume/home roots, traversal, links/junctions, special devices and
    policy-owned or forbidden files. Not an OS sandbox for concurrent writers.
    """
    base = _local_path(root)
    if not base.is_absolute() or base.is_symlink() or base.resolve(strict=True) != base:
        raise ValueError("Choose an existing, canonical workspace directory.")
    if not base.is_dir() or base == Path(base.anchor) or base == Path.home().resolve():
        raise ValueError("Choose a specific project, not a drive or home directory.")
    _local_path(relative)
    win = PureWindowsPath(relative)
    if win.anchor or ".." in win.parts or ":" in relative:
        raise ValueError("Use a relative path inside the selected workspace.")
    target = base.joinpath(*win.parts)
    resolved = target.resolve(strict=must_exist)
    if resolved != target or not resolved.is_relative_to(base):
        raise ValueError("Linked paths are outside the workspace policy.")
    for current in (base, target):
        ok, reason = check_path_allowed(str(current))
        if not ok:
            raise ValueError(reason)
    return resolved


def is_auto() -> bool:
    return load_config().get("mode") == "auto"


def load_mode() -> str:
    mode = load_config().get("mode", "ask")
    return mode if mode in ("read-only", "ask", "auto") else "read-only"


# --- Этап 1.1: классификация инструментов по рискам ---
# read: только читает, ничего не меняет.
# interact: двигает курсор/окна/буфер, но не выполняет код и не пишет файлы.
# mutate: меняет файлы/вкладки/состояние (обратимо или нет).
# exec: выполняет произвольный код (команды, JS, SSH).
# network: уходит наружу (скачивание, отправка, поиск).
TOOL_RISK: dict[str, str] = {
    # vision / чтение
    "screen_see": "read", "screen_region": "read", "screen_burst": "read",
    "window_shot": "read", "pixel_color": "read", "mouse_position": "read",
    "screen_info": "read", "screenshot_diff": "read",
    "ui_snapshot": "read", "ui_find": "read", "assert_ui": "read",
    "windows_list": "read", "window_find": "read", "get_active_window": "read",
    "wait_for_window": "read", "wait_for_ui_element": "read",
    "wait_for_change": "read", "wait_for_process": "read",
    "video_info": "read", "clipboard_get": "read", "clipboard_get_image": "read",
    "fs_list": "read", "fs_read": "read", "fs_stat": "read", "fs_find": "read",
    "process_list": "read", "process_find": "read",
    "sys_info": "read", "net_check": "network", "env_get": "read",
    "browser_tabs": "read", "browser_active_tab": "read",
    "browser_history_search": "read",
    "logs_tail": "read", "aipc_status": "read",
    "notify_user": "interact", "sleep": "read",
    # взаимодействие без выполнения кода
    "mouse_move": "interact", "mouse_click": "interact", "mouse_drag": "interact",
    "mouse_double_click": "interact", "mouse_right_click": "interact",
    "mouse_middle_click": "interact", "scroll": "interact",
    "type_text": "interact", "press_key": "interact",
    "key_down": "interact", "key_up": "interact",
    "focus_type": "interact", "open_app": "exec",
    "window_focus": "interact", "window_manage": "mutate",
    "clipboard_set": "interact", "clipboard_set_image": "interact",
    "browser_goto": "network", "browser_close_tab": "mutate",
    "ask_user": "interact", "audio_listen": "mutate",
    "video_frames": "interact",
    # изменения состояния
    "fs_write": "mutate", "fs_delete": "mutate", "fs_move": "mutate",
    "fs_mkdir": "mutate",
    # выполнение кода
    "run_cmd": "exec", "ssh_exec": "exec", "browser_eval": "exec",
    # сеть
    "ssh_sftp_get": "network", "ssh_sftp_put": "network",
    "download_file": "network", "web_search_pc": "network",
}

READONLY_MUTATING = frozenset(name for name, risk in TOOL_RISK.items() if risk != "read")
_RISKS = frozenset({"read", "interact", "mutate", "exec", "network"})


def register_trusted_tools(mapping: Mapping[str, str]) -> None:
    """Startup only: register fixed application-owned tool names and risks atomically."""
    declared = dict(mapping)
    for name, risk in declared.items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", name):
            raise ValueError("Invalid registered tool name.")
        if risk not in _RISKS or (name in TOOL_RISK and TOOL_RISK[name] != risk):
            raise ValueError(f"Unknown or conflicting risk for {name}.")
    TOOL_RISK.update(declared)


def mode_denial(tool: str, mode: str) -> str:
    """First gate even for auto. Unknown tools or invalid modes cannot execute."""
    risk = TOOL_RISK.get(tool)
    if risk not in _RISKS:
        return "Tool not registered in the local safety policy."
    if mode not in ("read-only", "ask", "auto"):
        return "Invalid safety mode."
    if mode == "read-only" and risk != "read":
        return f"Read-only mode blocks {risk} operations."
    return ""


# В режиме ask сервер требует подтверждения человека для этих классов.
CONFIRM_RISKS = frozenset({"mutate", "exec", "network"})

# Клавиатура/мышь, для которых в чувствительных окнах тоже нужно подтверждение.
# mouse_move/scroll осознанно вне списка: движение курсора следов не оставляет.
SENSITIVE_GATED = frozenset({
    "mouse_click", "mouse_double_click", "mouse_right_click",
    "mouse_middle_click", "mouse_drag",
    "type_text", "press_key", "key_down", "key_up",
    "focus_type", "clipboard_set", "clipboard_set_image", "open_app",
    "window_focus", "window_manage", "browser_goto", "browser_close_tab",
})

# Подстроки заголовков чувствительных окон (менеджеры паролей, крипто, банки).
SENSITIVE_WINDOWS = (
    "keepass", "keepassxc", "1password", "bitwarden", "lastpass",
    "dashlane", "nordpass", "passman", "password safe",
    "metamask", "ledger", "trezor", "exodus", "trust wallet",
    "seed", "wallet", "сбер", "sber", "тиньк", "t-bank", "втб",
    "альфа-банк", "банк", "bank", "private", "secret",
)


def risk_of(tool: str) -> str:
    """Класс риска инструмента. Неизвестный tool — консервативно mutate."""
    return TOOL_RISK.get(tool, "mutate")


def safety_cfg() -> dict:
    """Секция safety конфига (пустой dict при проблемах)."""
    try:
        return load_config().get("safety", {}) or {}
    except Exception:
        return {}


def confirm_timeout() -> int:
    try:
        return max(10, min(600, int(safety_cfg().get("confirm_timeout", 120))))
    except Exception:
        return 120


def allow_minutes() -> int:
    try:
        return max(1, min(120, int(safety_cfg().get("allow_minutes", 10))))
    except Exception:
        return 10


def run_cmd_policy() -> str:
    """deny (по умолчанию) или allowlist: в allowlist-режиме разрешены только
    команды из safety.cmd_allowlist, остальное требует подтверждения."""
    try:
        v = str(safety_cfg().get("run_cmd_policy", "deny")).lower()
    except Exception:
        v = "deny"
    return v if v in ("deny", "allowlist") else "deny"


def cmd_allowlisted(cmd: str) -> bool:
    """Each simple segment must match an explicit token prefix (never a substring).

    Not a shell parser: redirects, expansions, quoting, grouped expressions, etc.
    always need separate human approval. Unrestricted arguments are not a sandbox.
    """
    allowed = safety_cfg().get("cmd_allowlist", [])
    if not isinstance(allowed, list) or not isinstance(cmd, str) or not cmd.strip():
        return False
    if len(cmd) > 4096 or len(allowed) > 256:
        return False
    # Screen out syntax we cannot safely classify before normalising anything.
    chunks = re.split(r"&&|\|\||[;&|\n]", cmd)
    def words(value: str):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_./:\\ -]+", value):
            return ()
        tokens = tuple(value.split())
        return tuple(v.casefold() for v in tokens) if os.name == "nt" else tokens
    rules = [w for p in allowed if (w := words(p))]
    for chunk in chunks:
        tokens = words(chunk)
        if not tokens or not any(tokens[:len(rule)] == rule for rule in rules):
            return False
    return True


def cmd_needs_confirm(cmd: str) -> bool:
    """В allowlist-режиме команда вне списка требует подтверждения
    даже в auto. В deny-режиме решает класс риска (см. server)."""
    return run_cmd_policy() == "allowlist" and not cmd_allowlisted(cmd)


def window_is_consent_surface(title: str) -> bool:
    """Titles of AiPC's own approval/review surfaces. They are never action targets."""
    compact = " ".join((title or "").casefold().split())
    return compact.startswith(("aipc |", "aipc: разрешить действие", "aipc: требуется решение"))


def window_is_sensitive(title: str) -> bool:
    """Заголовок активного окна похож на чувствительное (пароли/банки)?"""
    low = (title or "").lower()
    if not low:
        return False
    if window_is_consent_surface(title):
        return True
    words = list(SENSITIVE_WINDOWS)
    try:
        extra = safety_cfg().get("sensitive_windows_extra", []) or []
        words += [str(w).lower() for w in extra]
    except Exception:
        pass
    return any(w and w in low for w in words)


def _allow_path():
    return config_dir() / "allow.json"


def allow_key(tool: str, summary: str) -> str:
    """Стабильный ключ «того же действия» для временного разрешения."""
    raw = f"{tool}::{summary}".encode("utf-8", "replace")
    return hashlib.sha1(raw).hexdigest()[:24]


_allow_lock = threading.RLock()
_MAX_ALLOWS = 256


def _load_allows() -> dict:
    import json
    try:
        p = _allow_path()
        if p.is_file() and not p.is_symlink() and p.stat().st_size <= 64 * 1024:
            data = json.loads(p.read_bytes())
            if isinstance(data, dict):
                return data
    except (ValueError, OSError, TypeError):
        pass
    return {}


def _save_allows(data: dict) -> None:
    """Replace atomically; a failed write cannot turn a denial into approval."""
    import json
    tmp = None
    try:
        target = _allow_path()
        if target.is_symlink():
            return
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".allow-", delete=False) as out:
            tmp = Path(out.name)
            json.dump(data, out)
        tmp.replace(target)
    except OSError:
        pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def _fresh_allows(data: dict) -> dict:
    now = _time.time()
    fresh = {k: v for k, v in data.items()
             if isinstance(k, str) and re.fullmatch(r"[a-f0-9]{24}", k)
             and type(v) in (float, int) and now < v <= now + 86401}
    # Keep the most recent expiring approvals. No unbounded cache.
    return dict(sorted(fresh.items(), key=lambda it: it[1])[-_MAX_ALLOWS:])


def is_allowed_timed(key: str) -> bool:
    with _allow_lock:
        data = _load_allows()
        fresh = _fresh_allows(data)
        if len(fresh) != len(data):
            _save_allows(fresh)
        return key in fresh


def grant_timed(key: str, minutes: int = 0) -> None:
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{24}", key):
        return
    try:
        mins = max(1, min(1440, int(minutes or allow_minutes())))
    except (ValueError, TypeError, OverflowError):
        return
    with _allow_lock:
        data = _fresh_allows(_load_allows())
        data[key] = _time.time() + mins * 60
        _save_allows(_fresh_allows(data))
