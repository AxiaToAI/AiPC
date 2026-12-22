"""Small, read-only UIA views for text-only agents. Windows; no fallback to desktop/OCR.

Call semantic_open once for a user-authorized foreground inspection. Use its opaque
handle to query the *same* bounded observation. Diffs require a second explicit
open; there is no watcher, key capture, action API, disk cache, or window selector.
Snapshot handles are process-local bearer capabilities for one trusted local stdio
client, NOT multi-tenant HTTP session IDs. Invalidate the store on session teardown.
"""
from __future__ import annotations

import ctypes
import json
import re
import secrets
import sys
import threading
import time
import unicodedata
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from functools import cached_property
from json.encoder import encode_basestring
from operator import attrgetter
from typing import Callable, Sequence

_TTL, _CAPACITY = 60.0, 4
_MAX_VISITS, _MAX_DEPTH = 320, 12
_TYPES = {
    "Window": "window", "Pane": "pane", "Group": "group", "Document": "document",
    "ToolBar": "toolbar", "MenuBar": "menubar", "Menu": "menu", "List": "list",
    "Tab": "tabs", "Tree": "tree", "Button": "button", "CheckBox": "check",
    "RadioButton": "radio", "MenuItem": "menuitem", "TabItem": "tab",
    "Hyperlink": "link", "ListItem": "item", "TreeItem": "treeitem",
    "Edit": "input", "ComboBox": "combo", "Slider": "slider",
    "ProgressBar": "progress", "ScrollBar": "scroll",
}
_BRANCH = {"window", "pane", "group", "document", "toolbar", "menubar", "menu",
           "list", "tabs", "tree"}
_NAMED = {"button", "check", "radio", "menuitem", "tab", "link", "item", "treeitem"}
_ROLES = frozenset(_TYPES.values())
# Static vocabulary only, not a cache of UI content. Quoted UTF-8 widths.
_TOKEN_WIDTH = {s: len(s) + 2 for s in (*_ROLES, "", "d", "f", "df")}
_WIRE_SIZE = attrgetter("wire_size")
def _quoted_size(value):
    return len(encode_basestring(value).encode("utf-8"))


def _token_size(value):
    known = _TOKEN_WIDTH.get(value)
    return known if known is not None else _quoted_size(value)

# Supplement the structural filter: omit sensitive-looking *labels*. This heuristic
# does not promise to recognize every secret mispublished by an app as a button.
_PRIVATE = re.compile(
    r"(?i)(?:password|passphrase|парол|секрет|密[码碼]|パスワード|mot de passe|contrase[ñn]a"
    r"|one.time|verification.code|recovery.code|api[ _-]?key|access[ _-]?token"
    r"|private[ _-]?key|bearer\s|://|@|[\\/]|\d{6,}|[A-Za-z0-9_=-]{24})"
)


@dataclass(frozen=True)
class _Node:
    id: int
    parent: int
    role: str
    label: str
    flags: str  # d: disabled; f: focused. Empty = neither.
    # Ephemeral provider identity only used for trustworthy cross-snapshot diff.
    runtime: tuple[int, ...] | None

    def row(self) -> list:
        return [self.id, self.parent, self.role, self.label, self.flags]

    @cached_property
    def wire_size(self) -> int:
        # Store a count, never a second encoded copy of sensitive UI metadata.
        # Brackets, four commas, two integer IDs and three JSON strings.
        # The C JSON string encoder matches ensure_ascii=False even for
        # quoted text, control characters and multilingual accessibility labels.
        return (6 + len(str(self.id)) + len(str(self.parent)) + _token_size(self.role)
                + _quoted_size(self.label) + _token_size(self.flags))


@dataclass(frozen=True)
class _Change:
    # Only small integer IDs and a one-character operator; no control text.
    op: str
    old: int
    new: int

    def row(self) -> list:
        return [self.op, self.old, self.new]

    @property
    def wire_size(self) -> int:
        return 7 + len(str(self.old)) + len(str(self.new))  # ["+",1,2]


_WIRE_ROWS = (_Node, _Change)


@dataclass(frozen=True)
class _Snapshot:
    target: tuple[int, int]
    nodes: tuple[_Node, ...]
    partial: bool
    expires: float

    # Lazy per-observation indexes reference only the already sanitized nodes.
    # No capture, query result, or old snapshot is retained in a global LRU.
    @cached_property
    def by_role(self) -> dict[str, list[_Node]]:
        index = defaultdict(list)
        for node in self.nodes:
            index[node.role].append(node)
        return dict(index)

    @cached_property
    def by_parent(self) -> dict[int, list[_Node]]:
        index = defaultdict(list)
        for node in self.nodes:
            index[node.parent].append(node)
        return dict(index)

    @cached_property
    def stats(self) -> tuple[dict, int, _Node | None]:
        return ({k: len(v) for k, v in self.by_role.items()},
                sum("d" in n.flags for n in self.nodes),
                next((n for n in self.nodes if "f" in n.flags), None))

    @cached_property
    def runtime_index(self) -> dict[tuple[int, ...] | None, _Node | None]:
        result = {}
        for node in self.nodes:
            key = node.runtime
            # Present -> None means an ambiguous key, distinct from a missing key.
            result[key] = node if key is not None and key not in result else None
        return result


_cache: OrderedDict[str, _Snapshot] = OrderedDict()
# Per-pair cache for repeated pages: no labels, HWNDs, PIDs or query strings.
# Drop as soon as either source handle is forgotten, expires or loses foreground.
_changes: OrderedDict[tuple[str, str], tuple[int, tuple[_Change, ...]]] = OrderedDict()
_lock = threading.Lock()
_capture_gate = threading.Lock()
_epoch = 0


def clear_semantic_cache() -> None:
    """Internal teardown hook. Not an MCP tool."""
    global _epoch
    with _lock:
        _epoch += 1
        _cache.clear()
        _changes.clear()


class _Unavailable(Exception):
    """Only raise with a fixed, non-user-controlled reason."""


def _good(**data) -> dict:
    return {"ok": True, "untrusted": True, **data}


def _bad(reason: str) -> dict:
    return {"ok": False, "reason": reason}


def _int(x, low, high) -> bool:
    return type(x) is int and low <= x <= high


def _active() -> tuple[int, int]:
    if sys.platform != "win32":
        raise _Unavailable("windows_uia_required")
    from ctypes import wintypes

    api = ctypes.windll.user32
    api.GetForegroundWindow.restype = wintypes.HWND
    hwnd = api.GetForegroundWindow()
    if not hwnd or not api.IsWindowVisible(wintypes.HWND(hwnd)) or api.IsIconic(wintypes.HWND(hwnd)):
        raise _Unavailable("no_visible_foreground")
    # A shell/desktop foreground is not an application selection. Never
    # substitute the desktop tree when the user has minimized everything.
    class_name = ctypes.create_unicode_buffer(256)
    if not api.GetClassNameW(wintypes.HWND(hwnd), class_name, len(class_name)):
        raise _Unavailable("no_visible_foreground")
    if class_name.value.casefold() in {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd"}:
        raise _Unavailable("desktop_out_of_scope")
    pid = wintypes.DWORD()
    if not api.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid)) or not pid.value:
        raise _Unavailable("no_visible_foreground")
    return int(hwnd), int(pid.value)


def _label(raw) -> str:
    if type(raw) is not str or len(raw) > 96:
        return ""
    # Remove control/format chars (bidi overrides etc.) before checking patterns.
    text = " ".join("".join(c for c in unicodedata.normalize("NFKC", raw)
                            if not unicodedata.category(c).startswith("C")).split())
    return "" if _PRIVATE.search(text) else text[:64]


def _rect(control):
    r = control.BoundingRectangle
    return (r.left, r.top, r.right, r.bottom)


def _runtime(control) -> tuple[int, ...] | None:
    try:
        # Wrapped UIA offers GetRuntimeId on Element rather than Control in
        # several versions. No raw runtime/automation IDs leave the process.
        key = tuple(control.Element.GetRuntimeId())
        return key if 0 < len(key) <= 32 and all(type(x) is int for x in key) else None
    except Exception:
        return None


def _walk(root, target: tuple[int, int], cap: int) -> tuple[tuple[_Node, ...], bool]:
    """Traverse bounded *visible* descendants, without GetChildren (unbounded)."""
    out: list[_Node] = []
    visited, partial = 0, False
    deadline = time.monotonic() + 2.0

    def full() -> bool:
        return visited >= _MAX_VISITS or len(out) >= cap or time.monotonic() >= deadline

    def visit(c, parent: int, depth: int, clip) -> None:
        nonlocal visited, partial
        if full():
            partial = True
            return
        visited += 1
        if _active() != target:
            raise _Unavailable("foreground_changed")
        try:
            # Always prune, not merely redact, hidden, protected, foreign-PID or
            # unknown controls. Never read ValuePattern, TextPattern or Edit.Name.
            if c.ProcessId != target[1] or c.IsPassword is not False or c.IsOffscreen is not False:
                return
            role = _TYPES.get(c.ControlTypeName.removesuffix("Control"))
            if not role or (depth and role == "window"):
                return
            if depth == 0 and c.NativeWindowHandle != target[0]:
                raise _Unavailable("foreground_unavailable")
            rect = _rect(c)
            if clip:
                rect = (max(rect[0], clip[0]), max(rect[1], clip[1]),
                        min(rect[2], clip[2]), min(rect[3], clip[3]))
            if rect[2] <= rect[0] or rect[3] <= rect[1]:
                return
            flags = ("" if c.IsEnabled else "d") + ("f" if c.HasKeyboardFocus else "")
            name = _label(c.Name) if role in _NAMED else ""
            node = _Node(len(out) + 1, parent, role, name, flags, _runtime(c))
            out.append(node)
            if role not in _BRANCH:
                return
            if depth >= _MAX_DEPTH:
                partial = True
                return
            child = c.GetFirstChildControl()
        except _Unavailable:
            raise
        except Exception:
            partial = True
            return
        # Some broken providers repeat the same child wrapper. Keep temporary
        # references, not only ids (Python may otherwise immediately reuse ids).
        # Distinct controls with duplicated UIA runtime IDs remain distinct.
        siblings = {}
        while child is not None:
            marker = id(child)
            if marker in siblings:
                partial = True
                break
            siblings[marker] = child
            if full():
                partial = True
                break
            visit(child, node.id, depth + 1, rect)
            try:
                child = child.GetNextSiblingControl()
            except Exception:
                partial = True
                break

    visit(root, 0, 0, None)
    if _active() != target:
        raise _Unavailable("foreground_changed")
    if not out:
        raise _Unavailable("foreground_unavailable")
    return tuple(out), partial


def _capture(target: tuple[int, int], cap: int) -> tuple[tuple[_Node, ...], bool]:
    try:
        import uiautomation as uia  # type: ignore
    except ImportError:
        raise _Unavailable("missing_uia") from None
    # Guard worker-thread COM initialization and lifetime.
    with uia.UIAutomationInitializerInThread():
        root = uia.ControlFromHandle(target[0])
        if root is None:
            raise _Unavailable("foreground_unavailable")
        return _walk(root, target, cap)


def _discard_locked(key):
    removed = _cache.pop(key, None)
    if removed is not None:
        for pair in tuple(_changes):
            if key in pair:
                del _changes[pair]
    return removed


def _discard_target(target):
    with _lock:
        for key, snap in tuple(_cache.items()):
            if snap.target == target:
                _discard_locked(key)


def _prune(now: float) -> None:
    for key in list(_cache):
        if _cache[key].expires <= now:
            _discard_locked(key)


def _get(handle: str) -> _Snapshot:
    if type(handle) is not str or len(handle) != 24:
        raise _Unavailable("invalid_or_expired_snapshot")
    with _lock:
        _prune(time.monotonic())
        snap = _cache.get(handle)
    if snap is None:
        raise _Unavailable("invalid_or_expired_snapshot")
    try:
        same = _active() == snap.target
    except Exception:
        same = False
    if not same:
        _discard_target(snap.target)
        raise _Unavailable("foreground_changed")
    return snap


def _one(handle, run):
    try:
        s = _get(handle)
        value = run(s)
        # A concurrent forget, teardown or expiry can win while building a
        # response. Do not return stale labels or revive a revoked observation.
        with _lock:
            if _cache.get(handle) is not s:
                raise _Unavailable("invalid_or_expired_snapshot")
            if s.expires <= time.monotonic():
                _discard_locked(handle)
                raise _Unavailable("invalid_or_expired_snapshot")
        return value
    except _Unavailable as err:
        return _bad(str(err))


def _n(s, id):
    if not _int(id, 1, len(s.nodes)):
        raise _Unavailable("node_not_found")
    return s.nodes[id - 1]


def _bytes(v) -> int:
    return len(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


_PAGE_FIXED = len(b'{"ok":true,"untrusted":true,"total":,"rows":[],"next":,"partial":}')
_MATCHED_FIXED = len(b',"matched":')


def _page(rows: Sequence, start: int, limit: int, budget_bytes: int, **meta) -> dict:
    if not (_int(start, 0, 1000) and _int(limit, 1, 100) and _int(budget_bytes, 512, 8192)):
        return _bad("invalid_page")
    # Account for exact compact UTF-8 once per row, not repeated dumps of the
    # growing response. Include changing cursor lengths, separators and envelope.
    total = len(rows)
    answer = _good(total=total, rows=[], next=None, **meta)
    end = min(total, start + limit)
    if start >= end:
        return answer
    # This optimization applies only to the two exact, bounded schemas we emit.
    # Preserve the generic path for alternate metadata or mixed row sequences.
    part = meta.get("partial")
    matched = meta.get("matched")
    if type(part) is bool and (len(meta) == 1 or (len(meta) == 2 and type(matched) is int)):
        used = _PAGE_FIXED + len(str(total)) + (4 if part else 5)
        if matched is not None:
            used += _MATCHED_FIXED + len(str(matched))
    else:
        used = _bytes(answer) - 4
    count = end - start
    if count >= 8 and budget_bytes - used >= count * 30:
        chunk = rows[start:end]
        if all(isinstance(r, _WIRE_ROWS) for r in chunk):
            # Monotonic sizes: each additional row adds more than the maximum
            # cursor-width change. If the last fits, so do all preceding rows.
            cursor = end if end < total else None
            if (used + count - 1 + sum(map(_WIRE_SIZE, chunk))
                    + (4 if cursor is None else len(str(cursor))) <= budget_bytes):
                answer["rows"] = [r.row() for r in chunk]
                answer["next"] = cursor
                return answer
    for i in range(start, end):
        row = rows[i]
        compact = isinstance(row, _WIRE_ROWS)
        nbytes = row.wire_size if compact else _bytes(row)
        content = used + (i != start) + nbytes
        cursor = i + 1 if i + 1 < total else None
        if content + (4 if cursor is None else len(str(cursor))) > budget_bytes:
            answer["next"] = i
            break
        answer["rows"].append(row.row() if compact else row)
        answer["next"] = cursor
        used = content
    return answer


def semantic_open(max_nodes: int = 96, preview_rows: int = 0) -> dict:
    """Capture the approved foreground window; optional preview_rows (1–16) includes page one without another request."""
    if not _int(max_nodes, 1, 256):
        return _bad("invalid_max_nodes")
    if not _int(preview_rows, 0, 16):
        return _bad("invalid_preview_rows")
    if not _capture_gate.acquire(blocking=False):
        return _bad("capture_in_progress")
    target = None
    try:
        target = _active()
        # If focus has observably moved, other handles can't later be replayed
        # by switching back to the old window. No watcher runs between calls.
        with _lock:
            epoch = _epoch
            for key, old in tuple(_cache.items()):
                if old.target != target:
                    _discard_locked(key)
        nodes, partial = _capture(target, max_nodes)
        if _active() != target:
            raise _Unavailable("foreground_changed")
        token = secrets.token_hex(12)
        with _lock:
            if epoch != _epoch:
                raise _Unavailable("observation_cleared")
            now = time.monotonic()
            _prune(now)
            while len(_cache) >= _CAPACITY:
                _discard_locked(next(iter(_cache)))
            _cache[token] = _Snapshot(target, nodes, partial, now + _TTL)
        result = _good(snapshot=token, count=len(nodes), partial=partial, ttl_s=int(_TTL),
                       columns=["id", "parent", "role", "label", "flags"], flags="d=disabled f=focused")
        if preview_rows:
            # Same rows and cursor as an explicit page, without duplicated
            # envelope/role legend or another tool round trip.
            page = _page(nodes, 0, preview_rows, 2048, partial=partial)
            result.update(rows=page["rows"], next=page["next"])
        return result
    except _Unavailable as err:
        if target is not None and str(err) == "foreground_changed":
            _discard_target(target)
        return _bad(str(err))
    except Exception:
        return _bad("foreground_unavailable")
    finally:
        _capture_gate.release()


def semantic_page(snapshot: str, start: int = 0, limit: int = 16, budget_bytes: int = 2048) -> dict:
    """Page captured compact rows [id,parent,role,label,flags]; start=next for more."""
    return _one(snapshot, lambda s: _page(s.nodes, start, limit, budget_bytes,
                                         partial=s.partial))


def semantic_find(snapshot: str, text: str = "", role: str = "", start: int = 0,
                  limit: int = 12, budget_bytes: int = 1536) -> dict:
    """Search captured control labels by literal substring and/or exact normalized role."""
    if type(text) is not str or len(text) > 64 or type(role) is not str or (role and role not in _ROLES):
        return _bad("invalid_filter")
    needle = unicodedata.normalize("NFKC", text).strip().casefold()
    if not needle and not role:
        return _bad("filter_required")
    def search(s):
        candidates = s.by_role.get(role, ()) if role else s.nodes
        hits = [n for n in candidates if needle in n.label.casefold()] if needle else candidates
        return _page(hits, start, limit, budget_bytes, partial=s.partial)
    return _one(snapshot, search)


def semantic_node(snapshot: str, node: int) -> dict:
    """Expand one compact ID to named fields, state and captured child count."""
    def describe(s):
        n = _n(s, node)
        return _good(id=n.id, parent=n.parent, role=n.role, label=n.label,
                     enabled="d" not in n.flags, focused="f" in n.flags,
                     captured_children=len(s.by_parent.get(node, ())))
    return _one(snapshot, describe)


def semantic_children(snapshot: str, parent: int, start: int = 0, limit: int = 16,
                      budget_bytes: int = 2048) -> dict:
    """List only the immediate children of one captured branch, with pagination."""
    def children(s):
        _n(s, parent)
        return _page(s.by_parent.get(parent, ()),
                     start, limit, budget_bytes, partial=s.partial)
    return _one(snapshot, children)


def semantic_path(snapshot: str, node: int) -> dict:
    """Get the breadcrumb from the foreground root to one captured control."""
    def path(s):
        n = _n(s, node)
        rows = [n.row()]
        while n.parent:
            n = _n(s, n.parent)
            rows.append(n.row())
        return _good(rows=list(reversed(rows)))
    return _one(snapshot, path)


def semantic_focus(snapshot: str) -> dict:
    """Report the captured focused control if visible and exposable, never its entered value."""
    def focus(s):
        n = s.stats[2]
        return _good(row=n.row() if n else None, partial=s.partial)
    return _one(snapshot, focus)


def semantic_summary(snapshot: str) -> dict:
    """Compact role histogram, disabled count and focus ID instead of resending the tree."""
    def summary(s):
        roles, disabled, focus = s.stats
        return _good(count=len(s.nodes), roles=dict(roles), disabled=disabled,
                     focus=focus.id if focus else None, partial=s.partial)
    return _one(snapshot, summary)


def _compute_changes(b, a):
    bk, ak = b.runtime_index, a.runtime_index
    matched, rows = 0, []
    for n in b.nodes:
        other = ak.get(n.runtime)
        if bk.get(n.runtime) is n and other is not None and other.role == n.role:
            matched += 1
        else:
            definite = not a.partial and bk.get(n.runtime) is n and n.runtime not in ak
            rows.append(_Change("-" if definite else "?", n.id, 0))
    for n in a.nodes:
        o = bk.get(n.runtime)
        if ak.get(n.runtime) is not n or o is None or o.role != n.role:
            definite = not b.partial and ak.get(n.runtime) is n and n.runtime not in bk
            rows.append(_Change("+" if definite else "?", 0, n.id))
            continue
        if o.label != n.label or o.flags != n.flags or bool(o.parent) != bool(n.parent):
            rows.append(_Change("~", o.id, n.id))
        elif n.parent and o.parent:
            old_parent, new_parent = b.nodes[o.parent - 1], a.nodes[n.parent - 1]
            if bk.get(old_parent.runtime) is not old_parent or ak.get(new_parent.runtime) is not new_parent:
                # The child has a stable identity; we don't know whether its
                # parent moved. Never silently claim a match from ambiguous IDs.
                rows.append(_Change("?", o.id, n.id))
            elif old_parent.runtime != new_parent.runtime:
                rows.append(_Change("~", o.id, n.id))
    return matched, tuple(rows)


def semantic_diff(before: str, after: str, start: int = 0, limit: int = 16,
                  budget_bytes: int = 2048) -> dict:
    """Diff explicit samples as [op,oldID,newID]: + added, - gone, ~ changed, ? identity/membership uncertain."""
    if not (_int(start, 0, 1000) and _int(limit, 1, 100) and _int(budget_bytes, 512, 8192)):
        return _bad("invalid_page")
    def compare(b, a):
        if b.target != a.target:
            return _bad("different_targets")
        if b is a:
            return _page((), start, limit, budget_bytes, matched=len(a.nodes), partial=a.partial)
        pair = (before, after)
        with _lock:
            entry = _changes.get(pair)
            if entry is not None:
                _changes.move_to_end(pair)
        if entry is None:
            entry = _compute_changes(b, a)
            with _lock:
                _prune(time.monotonic())
                # A concurrent forget or clear must not resurrect discarded data.
                if _cache.get(before) is not b or _cache.get(after) is not a:
                    return _bad("invalid_or_expired_snapshot")
                _changes[pair] = entry
                if len(_changes) > _CAPACITY:
                    _changes.popitem(last=False)
        return _page(entry[1], start, limit, budget_bytes, matched=entry[0],
                     partial=b.partial or a.partial)
    return _one(before, lambda b: _one(after, lambda a: compare(b, a)))


def semantic_forget(snapshot: str) -> dict:
    """Forget one observation immediately, even after its window loses focus."""
    if type(snapshot) is not str or len(snapshot) != 24:
        return _bad("invalid_or_expired_snapshot")
    with _lock:
        _prune(time.monotonic())
        if _discard_locked(snapshot) is None:
            return _bad("invalid_or_expired_snapshot")
    return {"ok": True}


SEMANTIC_TOOLS: tuple[Callable[..., dict], ...] = (
    semantic_open, semantic_summary, semantic_page, semantic_find, semantic_node,
    semantic_children, semantic_path, semantic_focus, semantic_diff, semantic_forget,
)
