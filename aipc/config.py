"""Конфиг AiPC: ~/.aipc/config.yaml с дефолтами."""
from __future__ import annotations

import os
import threading
import tempfile
from copy import deepcopy
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None

SAFETY_VERSION = 4

DEFAULTS = {
    "mode": "ask",  # ask | auto | read-only
    "lang": "en",  # en | ru — язык меню (EN база). Устарело: см. language.
    "language": "en",  # en | ru — канонический ключ языка меню
    "ui": {"theme": "green", "animations": False, "center": False},
    "update": {"auto_check": True},  # фоновая проверка релизов на новом гите
    "server": {"host": "127.0.0.1", "port": 18789},
    "screen": {"max_width": 1280},
    "browser": {"cdp_port": 9222},
    "ssh_hosts": {},
    "web_search": {"provider": "duckduckgo"},
    "installer": {"auto_register": False},  # не трогать IDE-конфиги при каждом запуске меню
    "safety": {
        "deny_cmd": [
            "format ",
            "rm -rf /",
            ":(){:|:&};:",
            "mimikatz",
            "sekurlsa",
            "ntdsutil",
            "vssadmin delete",
            "vssadmin resize",
            "bcdedit",
            "cipher /w",
            "wevtutil cl ",
            "wevtutil clear-log",
            "certutil -decode",
            "certutil -urlcache",
            "bitsadmin /transfer",
            "powershell -e ",
            "powershell -enc ",
            "powershell --encode",
            "powershell /e",
            "pwsh -e",
            "pwsh -enc",
            " -encodedcommand ",
            "frombase64string",
            "invoke-expression",
            "iex ",
            "iex(",
            "get-childitem env:",
            "gci env:",
            "dir env:",
            "[environment]::getenvironmentvariables",
            "reg delete hklm",
            "reg add hklm",
            "rd /s /q c:\\windows",
            "rd /s /q c:/windows",
            "del /f /s /q c:\\windows",
            "takeown /f c:\\windows",
            "icacls c:\\windows",
            "net user ",
            "net localgroup administrators",
            "schtasks /create",
            "sc create",
            "wmic shadowcopy delete",
        ],
        "deny_paths": [
            "**/Cookies/**",
            "**/Login Data**",
            "**/id_rsa",
            "**/id_ed25519",
            "**/*.pem",
            "**/*.pfx",
            "**/*.p12",
            "**/*.kdbx",
            "**/NTUSER.DAT*",
            "**/SAM*",
            "**/SECURITY*",
            # Те же имена без пути — ловят относительные пути (vault.pfx, id_rsa)
            "id_rsa",
            "id_ed25519",
            "*.pem",
            "*.pfx",
            "*.p12",
            "*.kdbx",
            "C:\\Windows\\System32\\*",
            # Хранилища секретов, облачные ключи, окружения, кошельки,
            # профили браузеров (токены сессий), мессенджеры.
            "**/.ssh/**",
            "**/.git/**",
            "**/.aipc/**",
            "**/.azure/**",
            "**/.config/gcloud/**",
            "**/.cache/huggingface/token",
            ".netrc",
            "_netrc",
            ".npmrc",
            ".pypirc",
            "**/.aws/**",
            "**/.kube/**",
            "**/.gnupg/**",
            "**/.password-store/**",
            "**/.env",
            "**/.env.*",
            "**/wallet.dat",
            "**/*.wallet",
            "**/Local State*",
            "**/Web Data*",
            "**/leveldb/**",
            "**/Local Storage/**",
            "**/Session Storage/**",
            "**/tdata/**",
            ".env",
            ".env.*",
        ],
        "allow_ssh_keys": False,  # reserved; MCP reads of private keys always denied
        # Этап 1.1-1.2: подтверждения и allowlist (только additive-ключи).
        "confirm_timeout": 120,  # секунд ждать человека, потом denied_timeout
        "allow_minutes": 10,  # запасной срок «запомнить» (если пресетов нет)
        "allow_presets": [10, 60],  # вариации времени в окне подтверждения
        "run_cmd_policy": "deny",  # deny | allowlist (см. cmd_allowlist)
        "cmd_allowlist": [],  # префиксы команд для allowlist-режима
        "sensitive_windows_extra": [],  # свои подстроки чувствительных окон
        "taint_guard": True,  # подтверждать опасное после недоверенного ввода даже в auto
        "taint_window": 10,  # ...если untrusted был в последних N вызовах
        "max_calls_per_min": 120,  # лимит скорости вызовов tools
        "loop_repeat": 10,  # один и тот же вызов N раз подряд = loop_guard
        "max_download_mb": 200,  # потолок скачивания (download_file, sftp)
    },
}


def config_dir() -> Path:
    base = os.environ.get("AIPC_HOME") or str(Path.home() / ".aipc")
    p = Path(base)
    # Windows mkdir on an existing directory is expensive (failed create plus
    # stat). Keep a live directory check on each call, with creation on demand;
    # no directory or policy existence cache and no stale permission state.
    if not p.is_dir():
        p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return config_dir() / "config.yaml"


# Cache only the parsed configuration, never the active-window, panic, permission
# or human approval state. Every caller checks the on-disk fingerprint, without a TTL.
_config_lock = threading.RLock()
_cached_path = None
_cached_signature = None
_cached_config = None


def _fingerprint(path: Path):
    try:
        st = path.stat()
        return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    except FileNotFoundError:
        return None


# Config values come from the restricted YAML loader. The common shape is
# dictionaries and lists of immutable scalar values. Avoid deepcopy dispatch for
# each scalar (particularly long deny lists), but preserve container aliasing,
# recursive references, and unusual safe YAML types via the shared deepcopy memo.
_CONFIG_ATOMIC = frozenset((str, int, float, bool, bytes, type(None)))


def _clone_config(value, memo=None):
    kind = type(value)
    if kind in _CONFIG_ATOMIC:
        return value
    if memo is None:
        memo = {}
    ident = id(value)
    if ident in memo:
        return memo[ident]
    if kind is dict:
        result = {}
        memo[ident] = result
        for key, item in value.items():
            copied_key = key if type(key) in _CONFIG_ATOMIC else _clone_config(key, memo)
            result[copied_key] = item if type(item) in _CONFIG_ATOMIC else _clone_config(item, memo)
        return result
    if kind is list:
        result = []
        memo[ident] = result
        result.extend(item if type(item) in _CONFIG_ATOMIC else _clone_config(item, memo)
                      for item in value)
        return result
    return deepcopy(value, memo)


def _fail_closed():
    cfg = _clone_config(DEFAULTS)
    cfg["mode"] = "read-only"
    return cfg


def _parse_config(path: Path, sig) -> dict:
    cfg = _clone_config(DEFAULTS)
    if sig is None:
        return cfg
    if yaml is None or sig[2] > 1024 * 1024:
        raise ValueError("unreadable config")
    # C safe loader has the same restricted constructors as SafeLoader.
    data = yaml.load(path.read_text(encoding="utf-8"),
                     Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    if not isinstance(data, dict):
        raise ValueError("invalid config")
    for k, v in data.items():
        if isinstance(cfg.get(k), dict):
            if not isinstance(v, dict):
                raise ValueError("invalid config section")
            cfg[k] = {**cfg[k], **v}
        else:
            cfg[k] = v
    if cfg["mode"] not in ("ask", "auto", "read-only"):
        raise ValueError("invalid mode")
    return cfg


def _read_config_file(path: Path) -> dict:
    global _cached_path, _cached_signature, _cached_config
    key = os.path.abspath(path)
    with _config_lock:
        try:
            sig = _fingerprint(path)
            if key == _cached_path and sig == _cached_signature and _cached_config is not None:
                return _clone_config(_cached_config)
            cfg = _parse_config(path, sig)
            if _fingerprint(path) != sig:
                return _fail_closed()
            _cached_path, _cached_signature, _cached_config = key, sig, cfg
            return _clone_config(cfg)
        except Exception:
            # Don't cache failures: a concurrent rewrite or a permission error may
            # clear immediately, and old permissive settings must never be reused.
            return _fail_closed()


def _write_config(path: Path, cfg: dict) -> None:
    global _cached_path, _cached_signature, _cached_config
    with _config_lock:
        if yaml is None:
            return
        fd, tmp_name = tempfile.mkstemp(prefix=".config-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
            os.replace(tmp_name, path)
        finally:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass
            _cached_path = _cached_signature = _cached_config = None


def peek_config() -> dict:
    """Read settings for diagnostics without creating directories or writing migrations."""
    root = Path(os.environ.get("AIPC_HOME") or Path.home() / ".aipc")
    return _read_config_file(root / "config.yaml")


def load_config() -> dict:
    path = config_path()
    cfg = _read_config_file(path)
    # Never overwrite a malformed user file with recovered defaults.
    if cfg.get("mode") != "read-only":
        _upgrade_safety(cfg, path)
    else:
        _upgrade_safety(cfg, None)
    return cfg


def _upgrade_safety(cfg: dict, path) -> None:
    """Дотянуть deny-листы старых установок до актуальных (свои добавления не трем)."""
    try:
        safety = cfg.get("safety") or {}
        if safety.get("version") == SAFETY_VERSION:
            return
        def_safety = DEFAULTS["safety"]
        for key in ("deny_cmd", "deny_paths"):
            merged = list(def_safety.get(key, []))
            for item in safety.get(key, []) or []:
                if item not in merged:
                    merged.append(item)
            safety[key] = merged
        safety["version"] = SAFETY_VERSION
        cfg["safety"] = safety
        if yaml is not None and path is not None:
            try:
                _write_config(path, cfg)
            except Exception:
                pass
    except Exception:
        pass


def save_config(cfg: dict) -> Path:
    path = config_path()
    if yaml is None:
        return path
    _write_config(path, cfg)
    return path


def ensure_default_config() -> Path:
    path = config_path()
    if not path.exists():
        save_config(load_config())
    return path
