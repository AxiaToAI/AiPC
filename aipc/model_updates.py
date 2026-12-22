"""Opt-in model *names* discovery. No model calls, credentials, downloaded prompts or skills.

The only network destination is the public OpenRouter model list. Changes to
the feed cannot grant AiPC permissions or alter a curated model's instructions.
Import, status and cached_rows are completely offline and do not write files.
"""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import re
import ssl
import stat
import tempfile
import threading
import time
from pathlib import Path

HOST = "openrouter.ai"
PATH = "/api/v1/models"
SOURCE = "https://" + HOST + PATH
TTL = 86400
MAX_BYTES = 8 * 1024 * 1024
MAX_CACHE = 2 * 1024 * 1024
MAX_ROWS = 4096
MAX_SECONDS = 12
CONNECT_SECONDS = 4
MANUAL_BACKOFF = 45
AUTO_BACKOFF = 900

_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}/[a-z0-9][a-z0-9._-]{0,95}(?::[a-z0-9][a-z0-9_-]{0,23})?", re.ASCII)
_MEDIA = frozenset({"text", "image", "file", "audio", "video", "embeddings", "embedding"})
_WIRE_SLOT = threading.Lock()
_RESULTS = {"updated", "unchanged", "offline", "invalid_response", "cache_error", "busy", "cooldown", "idle"}


class InvalidFeed(ValueError):
    """No response data or remotes' prose is included in exceptions."""


def _model_id(value):
    return isinstance(value, str) and len(value) <= 160 and bool(_ID.fullmatch(value)) and ".." not in value


def _modalities(value):
    if (not isinstance(value, list) or not 1 <= len(value) <= 12
            or any(not isinstance(x, str) or x not in _MEDIA for x in value)):
        return None
    return tuple(sorted(set(value)))


def _records(data):
    """Only constrained identifiers + locally made labels leave this boundary."""
    seen = set()
    counts = {k: 0 for k in ("invalid_id", "invalid_metadata", "not_chat", "duplicate")}
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise InvalidFeed("not_model_list")
    incoming = data["data"]
    if not 1 <= len(incoming) <= MAX_ROWS:
        raise InvalidFeed("row_limit")
    for row in incoming:
        if not isinstance(row, dict) or not _model_id(row.get("id")):
            counts["invalid_id"] += 1
            continue
        model, arc = row["id"], row.get("architecture")
        ctx = row.get("context_length")
        if not isinstance(arc, dict) or (ctx is not None and (type(ctx) is not int or not 1 <= ctx <= 256 * 1024 * 1024)):
            counts["invalid_metadata"] += 1
            continue
        ins, outs = _modalities(arc.get("input_modalities")), _modalities(arc.get("output_modalities"))
        if ins is None or outs is None:
            counts["invalid_metadata"] += 1
            continue
        if "text" not in ins or "text" not in outs:
            counts["not_chat"] += 1
            continue
        if model in seen:
            counts["duplicate"] += 1
            continue
        seen.add(model)
    if not seen or counts["invalid_id"] + counts["invalid_metadata"] > len(incoming) // 2:
        raise InvalidFeed("unusable_model_list")
    return sorted(seen), counts


def _rows(ids):
    # Never use the response's name, descriptions, URLs, aliases, ranking or
    # supported_parameters. In particular, "tools" or "image" cannot grant use.
    return [{"id": x, "title": x.split("/", 1)[1], "provider": x.split("/", 1)[0], "source": SOURCE} for x in ids]


def _strict_json(raw):
    def pairs(xs):
        obj = {}
        for k, v in xs:
            if k in obj:
                raise InvalidFeed("duplicate_json_key")
            obj[k] = v
        return obj
    def reject_constant(_):
        raise InvalidFeed("nonfinite_number")
    if len(raw) > MAX_BYTES:
        raise InvalidFeed("byte_limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError, UnicodeError) as exc:
        raise InvalidFeed("invalid_json") from exc


def _get_once():
    # Direct TLS: no redirects, proxy configuration, HTTP auth handlers, cookies,
    # API secrets, custom hosts, referers or runtime data are consulted.
    c = http.client.HTTPSConnection(HOST, 443, timeout=CONNECT_SECONDS, context=ssl.create_default_context())
    deadline = time.monotonic() + MAX_SECONDS
    try:
        c.request("GET", PATH, headers={"Accept": "application/json", "Accept-Encoding": "identity", "User-Agent": "AiPC-ModelCatalog/1"})
        with c.getresponse() as r:
            if 300 <= r.status < 400:
                raise InvalidFeed("redirect_rejected")
            if r.status != 200:
                raise OSError("unavailable")
            if (r.getheader("Content-Type", "").partition(";")[0].strip().lower() != "application/json"
                    or r.getheader("Content-Encoding", "identity").strip().lower() != "identity"):
                raise InvalidFeed("media_type")
            length = r.getheader("Content-Length")
            if length is not None and (not re.fullmatch(r"[0-9]{1,9}", length, re.ASCII) or int(length) > MAX_BYTES):
                raise InvalidFeed("byte_limit")
            out = bytearray()
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError("deadline")
                piece = r.read1(min(65536, MAX_BYTES + 1 - len(out)))
                if not piece:
                    break
                out.extend(piece)
                if len(out) > MAX_BYTES:
                    raise InvalidFeed("byte_limit")
            if length is not None and len(out) != int(length):
                raise InvalidFeed("incomplete")
            return bytes(out)
    finally:
        c.close()


def _download():
    # DNS resolution itself has no portable socket timeout. Bound caller wall
    # time too. Only one transport may outlive that deadline in this process.
    if not _WIRE_SLOT.acquire(blocking=False):
        raise TimeoutError("transport_busy")
    done = threading.Event()
    box = []
    def io():
        try:
            box.append(_get_once())
        except Exception as e:
            box.append(e)
        finally:
            _WIRE_SLOT.release()
            done.set()
    t = threading.Thread(target=io, name="AiPC public model list", daemon=True)
    try:
        t.start()
    except RuntimeError:
        _WIRE_SLOT.release()
        raise
    if not done.wait(MAX_SECONDS):
        raise TimeoutError("deadline")
    if isinstance(box[0], Exception):
        raise box[0]
    return box[0]


def _readonly(path, limit):
    try:
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit or getattr(st, "st_file_attributes", 0) & 0x400:
            return {}
        with path.open("rb") as f:
            raw = f.read(limit + 1)
        return _strict_json(raw) if len(raw) <= limit else {}
    except (OSError, InvalidFeed):
        return {}


def _atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=".model-catalog-", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            json.dump(value, f, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            with contextlib.suppress(OSError):
                tmp.unlink()


@contextlib.contextmanager
def _process_lease(path):
    # Kernel byte/file lock automatically releases after a crash. No timeout or
    # stale lock deletion can accidentally steal an active process's lease.
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise OSError("invalid_lock")
    with path.open("a+b") as f:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
            unlock = lambda: msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            unlock = lambda: fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        try:
            yield True
        finally:
            f.seek(0)
            unlock()


def _stamp(n, now):
    return n if type(n) is int and 0 < n <= now + 60 else None


class CatalogUpdates:
    """One local catalog and at most one asynchronous refresh per GUI process."""
    def __init__(self, home, *, fetch=_download, clock=time.time, publisher=None):
        self.home = Path(home)
        self.cache = self.home / "model-catalog-v1.json"
        self.prefs = self.home / "model-catalog-prefs-v1.json"
        self.attempt = self.home / "model-catalog-attempt-v1.json"
        self.fetch = fetch
        self.clock = clock
        self.publisher = publisher
        self.lock = threading.RLock()
        self.thread = None
        self.epoch = 0
        self.result = "idle"
        self._tag = None
        self._snap = (None, (), {})
        self._last_attempt = 0
        self._registry_synced = None
        self._registry_extra = None
        self._delta = (None, None)

    def _enabled(self):
        value = _readonly(self.prefs, 512)
        return isinstance(value, dict) and value.get("auto") is True

    def _snapshot(self):
        try:
            st = self.cache.lstat()
            tag = (st.st_size, st.st_mtime_ns, st.st_ino)
        except OSError:
            self._tag = None
            self._snap = (None, (), {})
            self._delta = (None, None)
            return self._snap
        if tag == self._tag:
            return self._snap
        obj = _readonly(self.cache, MAX_CACHE)
        snap = (None, (), {})
        delta = (None, None)
        now = int(self.clock())
        if (isinstance(obj, dict) and type(obj.get("schema_version")) is int and obj["schema_version"] == 1
                and obj.get("source") == SOURCE and _stamp(obj.get("checked_at"), now)):
            rows = obj.get("models")
            if isinstance(rows, list) and 1 <= len(rows) <= MAX_ROWS and all(isinstance(r, dict) and _model_id(r.get("id")) for r in rows):
                ids = tuple(sorted({r["id"] for r in rows}))
                stats = obj.get("rejected_rows")
                stats = {k: n for k, n in (stats.items() if isinstance(stats, dict) else ()) if k in {"invalid_id", "invalid_metadata", "not_chat", "duplicate"} and type(n) is int and 0 <= n <= MAX_ROWS}
                if len(ids) == len(rows):
                    snap = (obj["checked_at"], ids, stats)
                    change = obj.get("changes")
                    if isinstance(change, dict) and all(type(change.get(k)) is int and 0 <= change[k] <= MAX_ROWS for k in ("added", "removed")):
                        delta = (change["added"], change["removed"])
        self._tag, self._snap, self._delta = tag, snap, delta
        return snap

    def cached_rows(self):
        with self.lock:
            return _rows(self._snapshot()[1])

    def status(self):
        with self.lock:
            checked, ids, rejected = self._snapshot()
            due = checked is None or self.clock() - checked >= TTL
            return {"enabled": self._enabled(), "running": self.thread is not None, "due": due,
                    "stale": bool(ids and due), "last_checked": checked, "count": len(ids),
                    "source": "openrouter", "last_result": "checking" if self.thread is not None else self.result,
                    "rejected_rows": dict(rejected), "registry_synced": self._registry_synced,
                    "registry_extra": self._registry_extra, "added_since_previous": self._delta[0],
                    "removed_since_previous": self._delta[1]}

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("enabled must be boolean")
        with self.lock:
            old = self._enabled()
            if old != enabled:
                self.epoch += 1
                try:
                    _atomic(self.prefs, {"auto": enabled})
                except OSError:
                    self.result = "cache_error"
            return self.status()

    def request_refresh(self, *, manual=False):
        if type(manual) is not bool:
            raise ValueError("manual must be boolean")
        with self.lock:
            state = self.status()
            if self.thread is not None or not manual and (not state["enabled"] or not state["due"]):
                return state
            if self._last_attempt and self.clock() - self._last_attempt < (MANUAL_BACKOFF if manual else AUTO_BACKOFF):
                self.result = "cooldown"
                return self.status()
            self.thread = threading.Thread(target=self._refresh, args=(self.epoch, manual), daemon=True, name="AiPC catalog refresh")
            try:
                self.thread.start()
            except RuntimeError:
                self.thread = None
                self.result = "cache_error"
            return self.status()

    def _refresh(self, epoch, manual):
        result = "cache_error"
        try:
            with _process_lease(self.home / ".model-catalog.lck") as owned:
                if not owned:
                    result = "busy"
                    return
                with self.lock:
                    if epoch != self.epoch or not manual and not self._enabled():
                        result = "idle"
                        return
                    now = int(self.clock())
                    previous, old_ids, _ = self._snapshot()
                    if not manual and previous is not None and now - previous < TTL:
                        result = "unchanged"
                        return
                    attempted = _readonly(self.attempt, 512)
                    last = _stamp(attempted.get("at"), now) if isinstance(attempted, dict) else None
                    if last is not None and now - last < (MANUAL_BACKOFF if manual else AUTO_BACKOFF):
                        result = "cooldown"
                        return
                    _atomic(self.attempt, {"at": now})
                    self._last_attempt = now
                try:
                    ids, rejected = _records(_strict_json(self.fetch()))
                except (InvalidFeed, ValueError, RecursionError):
                    result = "invalid_response"
                    return
                except (OSError, http.client.HTTPException, RuntimeError):
                    result = "offline"
                    return
                rows = _rows(ids)
                with self.lock:
                    if epoch != self.epoch or not manual and not self._enabled():
                        result = "idle"
                        return
                    now = int(self.clock())
                    changes = ({"added": len(set(ids) - set(old_ids)), "removed": len(set(old_ids) - set(ids))}
                               if previous is not None else None)
                    _atomic(self.cache, {"schema_version": 1, "source": SOURCE, "checked_at": now,
                                         "models": rows, "rejected_rows": rejected, "changes": changes})
                    self._tag = None
                    result = "unchanged" if tuple(ids) == old_ids else "updated"
                # Never call app/registry logic with the cache lock held.
                if self.publisher is not None:
                    try:
                        extra = self.publisher(rows)
                    except Exception:
                        # The verified cache remains usable after a registry restart.
                        with self.lock:
                            self._registry_synced = False
                            self._registry_extra = None
                    else:
                        with self.lock:
                            self._registry_synced = True
                            self._registry_extra = extra if type(extra) is int and 0 <= extra <= MAX_ROWS else None
        except (OSError, RuntimeError, ValueError):
            result = "cache_error"
        finally:
            with self.lock:
                self.result = result if result in _RESULTS else "cache_error"
                self.thread = None


_default = None
_default_lock = threading.Lock()


def _publish(rows):
    from .model_registry import install_discovery
    return install_discovery(rows)


def _service():
    global _default
    home = Path(os.environ.get("AIPC_HOME") or Path.home() / ".aipc")
    with _default_lock:
        if _default is None or _default.home != home:
            _default = CatalogUpdates(home, publisher=_publish)
        return _default


def status():
    return _service().status()


def set_enabled(enabled):
    return _service().set_enabled(enabled)


def request_refresh(*, manual=False):
    return _service().request_refresh(manual=manual)


def cached_rows():
    return _service().cached_rows()

