"""AiPC 1.2: bounded, read-only workspace inspection and in-memory transformations.

Only three tools open files. The operator sets AIPC_WORKSPACE_DIR in the launch
environment; tools cannot set it, enumerate the disk, modify a file, or execute data.
"""

from __future__ import annotations

import csv
import difflib
import io
import json
import math
import os
import re
import stat
import statistics
import textwrap
import unicodedata
from collections import Counter
from datetime import date, timedelta
from functools import wraps
from pathlib import Path, PureWindowsPath
from typing import Callable

TOOLS: dict[str, Callable] = {}
TOOL_META: dict[str, dict] = {}
TEXT = 24576
OUTPUT = 8192
MAX_ROWS = 512
MAX_COLS = 40
_SURROGATE = re.compile(r"[\ud800-\udfff]")
_BINARY_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
WORKSPACE_ENV = "AIPC_WORKSPACE_DIR"
_ALLOWED_EXT = {".txt", ".md", ".rst", ".csv", ".tsv", ".json"}
_BAD_NAME = re.compile(
    r"credential|password|passwd|secret|token|keychain|keystore|wallet|ntuser|"
    r"cookie|(^|[._ -])(?:auth|login|vault|private|api[_-]?key|session|shadow|sam)(?:[._ -]|$)",
    re.I,
)
_BAD_DIRS = {
    "appdata",
    "application support",
    "library",
    "keychains",
    "mozilla",
    "firefox",
    "chrome",
    "chromium",
    "brave-browser",
    "user data",
    "microsoftedge",
    "profiles",
    "local storage",
    "session storage",
    "ssh",
    "gnupg",
    "kaggle",
    "windows",
    "system32",
    "programdata",
    "proc",
    "sys",
    "dev",
    "etc",
    "run",
}
_SECRET = re.compile(
    r"-----BEGIN [^-\n]{0,40}PRIVATE KEY-----|"
    r"(?:\bhf_|\bgh[pousr]_|\bgithub_pat_|\bsk-[a-zA-Z]|\bAKIA)[a-zA-Z0-9_-]{12,}|"
    r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}|"
    r"(?:password|passwd|api[_-]?key|secret(?:[_-]?key)?|access[_-]?token|"
    r"refresh[_-]?token|client[_-]?secret|authorization)[\"']?\s*[:=]\s*[\"']?[^\s,;}\]]+",
    re.I,
)


class Problem(ValueError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def _need(test, msg: str, reason: str = "bad_arg"):
    if not test:
        raise Problem(reason, msg)


def _small(s, limit=TEXT):
    _need(isinstance(s, str) and len(s) <= limit, "Text is missing or exceeds its size limit.")
    # Builtin ASCII strings cannot contain a surrogate. Non-ASCII takes the
    # original complete validation; never memoize pasted text.
    if not (type(s) is str and s.isascii()):
        _need(not _SURROGATE.search(s), "Invalid Unicode text.")
    return s


def _int(n, lo, hi):
    _need(type(n) is int and lo <= n <= hi, f"Expected an integer between {lo} and {hi}.")
    return n


def _clip(s, n=OUTPUT):
    return {"text": s[:n], "truncated": len(s) > n}


def _entry(category):
    def attach(fn):
        @wraps(fn)
        def run(*a, **kw):
            try:
                payload = fn(*a, **kw)
                _need(
                    len(json.dumps(payload, ensure_ascii=False, allow_nan=False)) <= OUTPUT * 2,
                    "Result exceeds reply limit; narrow the request.",
                    "limit",
                )
                return {"ok": True, **payload, "untrusted": True}
            except Problem as ex:
                return {"ok": False, "reason": ex.reason, "error": str(ex)}
            except (ValueError, KeyError, TypeError, csv.Error, OverflowError, RecursionError):
                return {
                    "ok": False,
                    "reason": "bad_arg",
                    "error": "Invalid input for this operation.",
                }
            except (OSError, UnicodeError):
                return {
                    "ok": False,
                    "reason": "unavailable",
                    "error": "Document unavailable or unreadable.",
                }

        TOOLS[fn.__name__] = run
        TOOL_META[fn.__name__] = {"category": category, "risk": "read", "untrusted": True}
        return run

    return attach


def _safe_name(s):
    return (
        s
        and not s.startswith((".", "~"))
        and s == s.rstrip(" .")
        and not _BAD_NAME.search(s)
        and s.casefold() not in _BAD_DIRS
        and not any(ord(c) < 32 or c in '<>:"|?*\\/' for c in s)
        and not re.fullmatch(r"(?i)(?:con|nul|prn|aux|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?", s)
    )


def _docpath(raw):
    raw = _small(raw, 400)
    parts = raw.split("/")
    _need(
        1 <= len(parts) <= 16
        and all(_safe_name(p) and len(p) <= 128 for p in parts)
        and not PureWindowsPath(raw).anchor,
        "Only relative, non-sensitive document paths are allowed.",
        "denied",
    )
    _need(Path(parts[-1]).suffix.lower() in _ALLOWED_EXT, "Unsupported document type.", "denied")
    val = os.environ.get(WORKSPACE_ENV)
    _need(
        bool(val),
        "Configure AIPC_WORKSPACE_DIR locally before reading a document.",
        "workspace_unset",
    )
    root = Path(val)
    _need(
        root.is_absolute()
        and not str(root).startswith(("//", "\\\\"))
        and root.parent != root
        and root != Path.home()
        and root not in Path.home().parents
        and all(_safe_name(x) for x in root.parts[1:]),
        "Choose a dedicated local project directory, not a protected or system directory.",
        "denied",
    )
    from .policy import check_path_allowed

    path = root.joinpath(*parts)
    allowed, _ = check_path_allowed(str(path))
    _need(allowed, "Document is blocked by local policy.", "denied")
    return root, parts, path


def _win_final(fd, path):
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    name = kernel.GetFinalPathNameByHandleW
    name.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    name.restype = wintypes.DWORD
    buf = ctypes.create_unicode_buffer(32768)
    count = name(msvcrt.get_osfhandle(fd), buf, len(buf), 0)
    _need(
        0 < count < len(buf) and buf.value.startswith("\\\\?\\"),
        "Could not verify the opened file.",
        "denied",
    )
    actual = buf.value[4:]
    _need(
        os.path.normcase(actual) == os.path.normcase(str(path)) and not actual.startswith("UNC"),
        "File identity changed or resolves outside the selected path.",
        "denied",
    )


def _open_doc(root, parts, path):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        drive_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        drive_type.argtypes, drive_type.restype = [wintypes.LPCWSTR], wintypes.UINT
        _need(
            drive_type(root.anchor) in (2, 3), "Only local project volumes are allowed.", "denied"
        )
        for p in [*reversed(path.parents), path]:
            st = p.lstat()
            _need(
                not (st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                "Linked documents or directories are blocked.",
                "denied",
            )
        _need(stat.S_ISREG(st.st_mode), "Only regular documents are allowed.", "denied")
        fd = os.open(path, os.O_RDONLY | os.O_BINARY)
        try:
            _win_final(fd, path)
        except BaseException:
            os.close(fd)
            raise
        return fd
    _need(
        os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY"),
        "Safe workspace access is unavailable on this system.",
        "denied",
    )
    directory = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    # Open from the filesystem root and pin each directory before descending.
    cur = os.open(root.anchor, directory)
    try:
        for part in root.parts[1:]:
            child = os.open(part, directory, dir_fd=cur)
            os.close(cur)
            cur = child
        dev = os.fstat(cur).st_dev
        for part in parts[:-1]:
            child = os.open(part, directory, dir_fd=cur)
            os.close(cur)
            cur = child
            _need(os.fstat(cur).st_dev == dev, "Nested mounted volume is blocked.", "denied")
        item = os.stat(parts[-1], dir_fd=cur, follow_symlinks=False)
        _need(
            stat.S_ISREG(item.st_mode) and item.st_dev == dev and item.st_nlink == 1,
            "Only ordinary documents on the selected volume are allowed.",
            "denied",
        )
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(parts[-1], flags, dir_fd=cur)
        try:
            opened = os.fstat(fd)
            _need(
                opened.st_dev == item.st_dev and opened.st_ino == item.st_ino,
                "File identity changed; retry with a stable file.",
                "denied",
            )
        except BaseException:
            os.close(fd)
            raise
        return fd
    finally:
        os.close(cur)


def _document(raw):
    root, parts, path = _docpath(raw)
    fd = _open_doc(root, parts, path)
    with os.fdopen(fd, "rb") as f:
        a = os.fstat(f.fileno())
        _need(
            stat.S_ISREG(a.st_mode) and a.st_nlink == 1,
            "Only regular, singly linked documents are allowed.",
            "denied",
        )
        _need(a.st_size <= 65536, "Document exceeds 64 KiB.", "limit")
        data = f.read(65537)
        b = os.fstat(f.fileno())
        _need(
            len(data) <= 65536
            and a.st_size == b.st_size == len(data)
            and a.st_mtime_ns == b.st_mtime_ns
            and b.st_nlink == 1,
            "Document changed; retry with a stable file.",
            "unavailable",
        )
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Problem("denied", "Only UTF-8 documents are allowed.") from None
    _need(
        not _BINARY_CONTROL.search(text),
        "Binary document blocked.",
        "denied",
    )
    _need(
        not _SECRET.search(text),
        "Document resembles secret material and cannot be returned.",
        "denied",
    )
    return text, len(data)


@_entry("workspace")
def workspace_excerpt(path: str, first_line: int = 1, line_count: int = 20) -> dict:
    """Read up to 100 lines of one selected UTF-8 project document (1-based)."""
    _int(first_line, 1, 65537)
    _int(line_count, 1, 100)
    s, _ = _document(path)
    lines = s.splitlines()
    return {
        **_clip("\n".join(lines[first_line - 1 : first_line - 1 + line_count])),
        "total_lines": len(lines),
        "first_line": first_line,
    }


@_entry("workspace")
def workspace_format(path: str) -> dict:
    """Inspect one document's line endings, indentation, size and final newline without returning its text."""
    s, n = _document(path)
    lines = s.splitlines()
    crlf = s.count("\r\n")
    return {
        "bytes": n,
        "lines": len(lines),
        "crlf": crlf,
        "lf": s.count("\n") - crlf,
        "cr": s.count("\r") - crlf,
        "final_newline": s.endswith(("\r", "\n")),
        "tab_indented": sum(x.startswith("\t") for x in lines),
        "space_indented": sum(x.startswith(" ") for x in lines),
    }


@_entry("workspace")
def workspace_compare(left_path: str, right_path: str, context: int = 2) -> dict:
    """Preview a bounded line diff between two named documents, never writing either."""
    _int(context, 0, 5)
    a, _ = _document(left_path)
    b, _ = _document(right_path)
    return _diff(a, b, context)


def _diff(a, b, context):
    _int(context, 0, 5)
    x = a.splitlines(keepends=True)
    y = b.splitlines(keepends=True)
    _need(max(len(x), len(y)) <= 512, "Diff limit: 512 lines per input.", "limit")
    chunks = difflib.unified_diff(x, y, "before", "after", n=context, lineterm="\n")
    out = []
    for line in chunks:
        out.append(
            line if line.endswith(("\r", "\n")) else line + "\n\\ No newline at end of file\n"
        )
    return {"equal": a == b, **_clip("".join(out))}


@_entry("text")
def text_metrics(text: str) -> dict:
    """Count Unicode characters, UTF-8 bytes, words, lines and blank lines."""
    text = _small(text)
    lines = text.splitlines()
    return {
        "characters": len(text),
        "bytes": len(text.encode()),
        "words": len(re.findall(r"\w+", text)),
        "lines": len(lines),
        "blank_lines": sum(not x.strip() for x in lines),
    }


@_entry("text")
def text_find_lines(text: str, term: str, case_sensitive: bool = True, limit: int = 15) -> dict:
    """Find literal matches and return numbered compact snippets, not a regex search."""
    text = _small(text)
    term = _small(term, 256)
    _int(limit, 1, 32)
    _need(term and type(case_sensitive) is bool, "Expected a search term and boolean.")
    key = term if case_sensitive else term.casefold()
    rows = []
    hits = 0
    for i, line in enumerate(text.splitlines(), 1):
        haystack = line if case_sensitive else line.casefold()
        if key not in haystack:
            continue
        hits += 1
        if len(rows) >= limit:
            continue
        start = 0
        if len(line) > 160:
            pos = haystack.index(key)
            # A folded character can expand (Straße -> strasse). Map to
            # source coordinates before choosing a snippet, not after.
            if not case_sensitive and not line.isascii():
                consumed = 0
                for source_pos, character in enumerate(line):
                    consumed += len(character.casefold())
                    if consumed > pos:
                        pos = source_pos
                        break
            if pos + len(term) > 160:
                start = max(0, pos - min(32, max(0, 160 - len(term))))
        row = {"line": i, "snippet": line[start : start + 160]}
        if start:
            row["start_column"] = start + 1
        rows.append(row)
    return {"hits": hits, "rows": rows, "truncated": hits > limit}


@_entry("text")
def text_chunk(text: str, offset: int = 0, budget: int = 1200) -> dict:
    """Page a long text by Unicode offset, preferring paragraph then line boundaries; pages reassemble exactly."""
    s = _small(text)
    _int(offset, 0, len(s))
    _int(budget, 64, 4096)
    stop = min(offset + budget, len(s))
    if stop < len(s):
        earliest = offset + budget // 2
        for separator in ("\n\n", "\n", " "):
            boundary = s.rfind(separator, earliest, stop)
            if boundary >= 0:
                stop = boundary + len(separator)
                break
    return {
        "text": s[offset:stop],
        "start": offset,
        "end": stop,
        "next_offset": stop if stop < len(s) else None,
        "total_characters": len(s),
    }


@_entry("text")
def text_reflow(text: str, width: int = 76) -> dict:
    """Rewrap paragraphs to a fixed character width, keeping blank paragraph boundaries."""
    text = _small(text)
    _int(width, 10, 160)
    paragraphs = re.split(r"\n[ \t]*\n+", text.replace("\r\n", "\n").replace("\r", "\n").strip())
    return _clip("\n\n".join(textwrap.fill(" ".join(p.split()), width) for p in paragraphs))


@_entry("text")
def text_replace_preview(text: str, old: str, new: str, count: int = 1) -> dict:
    """Preview an exact literal replacement as a line diff; never modifies files."""
    text = _small(text)
    old = _small(old, 256)
    new = _small(new, 256)
    _int(count, 1, 64)
    _need(old, "Replacement term must not be empty.")
    return {
        "replacements": min(count, text.count(old)),
        **_diff(text, text.replace(old, new, count), 1),
    }


@_entry("text")
def text_term_frequency(text: str, limit: int = 10) -> dict:
    """Rank normalized Unicode words by occurrence, breaking ties alphabetically."""
    text = _small(text)
    _int(limit, 1, 32)
    counts = Counter(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold()))
    return {
        "terms": [
            {"term": t[:120], "count": n}
            for t, n in sorted(counts.items(), key=lambda p: (-p[1], p[0]))[:limit]
        ]
    }


@_entry("text")
def text_unique_lines(text: str, ignore_case: bool = False) -> dict:
    """Drop duplicate lines in memory, preserving the first occurrence and input order."""
    _need(type(ignore_case) is bool, "Expected a boolean.")
    lines = _small(text).splitlines()
    seen = set()
    result = []
    for line in lines:
        k = line.casefold() if ignore_case else line
        if k not in seen:
            result.append(line)
            seen.add(k)
    return {"removed": len(lines) - len(result), **_clip("\n".join(result))}


_INVISIBLE_LAYOUT = re.compile(r"[\u200b\u2060\ufeff\u00ad]")


@_entry("text")
def text_whitespace_audit(text: str) -> dict:
    """Find trailing or invisible layout characters; return affected line numbers, not text."""
    value = _small(text)
    lines = value.splitlines()

    def report(pred):
        # Don't retain every affected line when the response allows only 32.
        shown = []
        count = 0
        for i, line in enumerate(lines, 1):
            if pred(line):
                count += 1
                if count <= 32:
                    shown.append(i)
        return {"count": count, "lines": shown}

    trailing = report(lambda line: line.endswith((" ", "\t")))
    if value.isascii():
        return {"trailing": trailing, "nbsp": {"count": 0, "lines": []},
                "invisible_format": {"count": 0, "lines": []}}
    return {"trailing": trailing, "nbsp": report(lambda line: "\u00a0" in line),
            "invisible_format": report(_INVISIBLE_LAYOUT.search)}



def _table(text, delimiter):
    _need(delimiter in (",", ";", "\t", "|"), "Unsupported delimiter.")
    # Strip at most one leading BOM as part of decoding a pasted spreadsheet.
    # Stream validation: an oversized input never allocates a row list past its cap.
    reader = csv.reader(io.StringIO(_small(text).removeprefix("\ufeff"), newline=""),
                        delimiter=delimiter, strict=True)
    head = next(reader, [])
    _need(
        1 <= len(head) <= MAX_COLS,
        "Expected a header with up to 40 columns and at most 512 data rows.",
    )
    _need(
        all(k.strip() and len(k) <= 100 for k in head) and len(set(head)) == len(head),
        "Empty, long or duplicate header names.",
    )
    rows = []
    for row in reader:
        if len(rows) >= MAX_ROWS:
            raise Problem("limit", "Expected at most 512 data rows.")
        if len(row) != len(head):
            raise Problem("bad_arg", "Inconsistent CSV row width.")
        rows.append(row)
    return head, rows


@_entry("table")
def table_shape(csv_text: str, delimiter: str = ",") -> dict:
    """Validate a delimited table and count its rows, columns and empty cells."""
    h, rows = _table(csv_text, delimiter)
    return {"columns": h, "rows": len(rows), "empty_cells": sum(r.count("") for r in rows)}


@_entry("table")
def table_select(
    csv_text: str, columns: list[str], first_row: int = 1, count: int = 10, delimiter: str = ","
) -> dict:
    """Project named columns and a positional window of data rows."""
    h, rows = _table(csv_text, delimiter)
    _int(first_row, 1, 513)
    _int(count, 1, 40)
    _need(
        isinstance(columns, list)
        and 1 <= len(columns) <= 12
        and all(isinstance(x, str) and x in h for x in columns)
        and len(set(columns)) == len(columns),
        "Unknown or duplicate column.",
    )
    ids = [h.index(x) for x in columns]
    return {
        "columns": columns,
        "rows": [[r[i] for i in ids] for r in rows[first_row - 1 : first_row - 1 + count]],
    }


@_entry("table")
def table_column_profile(csv_text: str, column: str, delimiter: str = ",") -> dict:
    """Profile one column: uniqueness, blanks, distinct lengths and most common values."""
    h, rows = _table(csv_text, delimiter)
    _need(column in h, "Unknown column.")
    idx = h.index(column)
    vals = [r[idx] for r in rows]
    counts = Counter(vals)
    return {
        "distinct": len(counts),
        "blanks": counts[""],
        "max_length": max(map(len, vals), default=0),
        "top": [
            {"value": v[:160], "count": n}
            for v, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:10]
        ],
    }


@_entry("table")
def table_group_sum(csv_text: str, group: str, value: str, delimiter: str = ",") -> dict:
    """Group a fully numeric column by exact category; invalid cells produce an error."""
    h, rows = _table(csv_text, delimiter)
    _need(group in h and value in h and group != value, "Expected two distinct columns.")
    g = h.index(group)
    v = h.index(value)
    groups = {}
    for row in rows:
        groups.setdefault(row[g], []).append(_finite(row[v]))
    _need(len(groups) <= 100, "Too many groups for a compact response.", "limit")
    return {
        "groups": [
            {"group": k, "sum": math.fsum(groups[k]), "rows": len(groups[k])}
            for k in sorted(groups)
        ]
    }


@_entry("table")
def table_key_check(csv_text: str, column: str, delimiter: str = ",") -> dict:
    """Check a primary-key candidate for missing or duplicate values, returning row numbers."""
    h, rows = _table(csv_text, delimiter)
    _need(column in h, "Unknown column.")
    seen = set()
    dup = []
    blank = []
    idx = h.index(column)
    for i, row in enumerate(rows, 1):
        k = row[idx]
        if not k.strip():
            blank.append(i)
        elif k in seen:
            dup.append(i)
        else:
            seen.add(k)
    return {
        "valid": not (blank or dup),
        "blank_count": len(blank),
        "duplicate_count": len(dup),
        "blank_rows": blank[:40],
        "duplicate_rows": dup[:40],
    }


@_entry("table")
def table_to_records(csv_text: str, delimiter: str = ",", count: int = 10) -> dict:
    """Convert the first rows to typed-as-text JSON records; never evaluates cells."""
    h, rows = _table(csv_text, delimiter)
    _int(count, 1, 40)
    return {"records": [dict(zip(h, r)) for r in rows[:count]], "truncated": len(rows) > count}


_JSON_KINDS = {type(None): "null", bool: "boolean", int: "number", float: "number",
               str: "string", list: "array", dict: "object"}


def _json(text, *, structure=False):
    # json.loads can decode escapes not present in the input scan. Unicode
    # scalar validation keeps every accepted response serializable as UTF-8.
    def scalar_string(value):
        if _SURROGATE.search(value):
            raise Problem("bad_arg", "Invalid Unicode text in JSON.")

    def pairs(xs):
        obj = {}
        for k, v in xs:
            _need(k not in obj, "Duplicate JSON property.")
            if not k.isascii():
                scalar_string(k)
            obj[k] = v
        return obj

    val = json.loads(
        _small(text),
        object_pairs_hook=pairs,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
    )
    counts = Counter() if structure else None
    max_depth = 0
    todo = [(val, 0)]
    n = 0
    while todo:
        node, dep = todo.pop()
        n += 1
        _need(n <= 4096 and dep <= 32, "JSON exceeds node/depth budget.", "limit")
        if counts is not None:
            counts[_JSON_KINDS[type(node)]] += 1
            if dep > max_depth:
                max_depth = dep
        if type(node) is dict:
            todo.extend((v, dep + 1) for v in node.values())
        elif type(node) is list:
            todo.extend((v, dep + 1) for v in node)
        elif type(node) is float:
            _need(math.isfinite(node), "Non-finite JSON number.")
        elif type(node) is str and not node.isascii():
            scalar_string(node)
    if structure:
        return {"root": _kind(val), "types": dict(counts), "max_depth": max_depth,
                "keys": sorted(val)[:40] if type(val) is dict else []}
    return val


def _kind(o):
    return _JSON_KINDS[type(o)]


@_entry("data")
def json_structure(json_text: str) -> dict:
    """Summarize JSON structure: top-level keys, node types and maximum nesting."""
    return _json(json_text, structure=True)


@_entry("data")
def json_pointer(json_text: str, pointer: str) -> dict:
    """Select one value by RFC 6901 JSON Pointer. Empty pointer selects the root."""
    node = _json(json_text)
    p = _small(pointer, 512)
    _need(not p or p.startswith("/"), "JSON Pointer must be empty or begin with '/'.")
    for raw in p.split("/")[1:]:
        _need(not re.search(r"~(?![01])", raw), "Invalid JSON Pointer escape.")
        k = raw.replace("~1", "/").replace("~0", "~")
        if type(node) is dict:
            _need(k in node, "Pointer target not found.", "not_found")
            node = node[k]
        elif type(node) is list and re.fullmatch(r"0|[1-9][0-9]{0,5}", k):
            i = int(k)
            _need(i < len(node), "Array index outside range.", "not_found")
            node = node[i]
        else:
            raise Problem("not_found", "Pointer target not found.")
    return {"value": node}


@_entry("data")
def json_changes(before: str, after: str, limit: int = 30) -> dict:
    """Diff JSON structurally, returning changed paths and change types, not value dumps."""
    a = _json(before)
    # Identical strings still have to pass the complete parser and both
    # limits. Do not equate nested booleans and numbers via Python equality.
    if type(before) is str and type(after) is str and before == after:
        _int(limit, 1, 64)
        return {"changes": [], "count": 0, "truncated": False}
    b = _json(after)
    _int(limit, 1, 64)
    out = []
    count = 0

    def add(p, op):
        nonlocal count
        count += 1
        if len(out) < limit:
            out.append({"path": p, "op": op})

    def walk(x, y, p):
        if _kind(x) != _kind(y):
            add(p, "replace")
        elif type(x) is dict:
            for k in sorted(set(x) | set(y)):
                q = p + "/" + k.replace("~", "~0").replace("/", "~1")
                if k not in x:
                    add(q, "add")
                elif k not in y:
                    add(q, "remove")
                else:
                    walk(x[k], y[k], q)
        elif type(x) is list:
            for i in range(max(len(x), len(y))):
                q = f"{p}/{i}"
                if i >= len(x):
                    add(q, "add")
                elif i >= len(y):
                    add(q, "remove")
                else:
                    walk(x[i], y[i], q)
        elif x != y:
            add(p, "replace")

    walk(a, b, "")
    return {"changes": out, "count": count, "truncated": count > limit}


@_entry("data")
def json_merge_preview(document: str, patch: str) -> dict:
    """Apply RFC 7396 JSON Merge Patch in memory and preview the merged value."""

    def merge(x, p):
        if type(p) is not dict:
            return p
        r = dict(x) if type(x) is dict else {}
        for k, v in p.items():
            if v is None:
                r.pop(k, None)
            else:
                r[k] = merge(r.get(k), v)
        return r

    return {"preview": merge(_json(document), _json(patch))}


def _finite(v):
    kind = type(v)
    if kind is str:
        _small(v, 80)
    elif kind is not int and kind is not float:
        raise Problem("bad_arg", "Expected a number.")
    f = float(v)
    if not (-1e100 <= f <= 1e100):  # also rejects NaN and both infinities
        raise Problem("bad_arg", "Expected a finite number of magnitude at most 1e100.")
    return f


@_entry("numeric")
def number_summary(values: list[float]) -> dict:
    """Summarize a finite sample with minimum, maximum, median, mean and population deviation."""
    _need(type(values) is list and 1 <= len(values) <= 1024, "Expected 1–1024 values.")
    v = [_finite(x) for x in values]
    return {
        "count": len(v),
        "min": min(v),
        "max": max(v),
        "mean": statistics.fmean(v),
        "median": statistics.median(v),
        "population_sd": statistics.pstdev(v),
    }


_UNITS = {
    "m": ("length", 1, 0),
    "cm": ("length", 0.01, 0),
    "mm": ("length", 0.001, 0),
    "km": ("length", 1000, 0),
    "in": ("length", 0.0254, 0),
    "ft": ("length", 0.3048, 0),
    "mi": ("length", 1609.344, 0),
    "kg": ("mass", 1, 0),
    "g": ("mass", 0.001, 0),
    "lb": ("mass", 0.45359237, 0),
    "s": ("time", 1, 0),
    "ms": ("time", 0.001, 0),
    "min": ("time", 60, 0),
    "h": ("time", 3600, 0),
    "K": ("temperature", 1, 0),
    "C": ("temperature", 1, 273.15),
    "F": ("temperature", 5 / 9, 273.15 - 32 * 5 / 9),
    "B": ("data", 1, 0),
    "KB": ("data", 1000, 0),
    "MB": ("data", 1e6, 0),
    "GB": ("data", 1e9, 0),
    "KiB": ("data", 1024, 0),
    "MiB": ("data", 1048576, 0),
    "GiB": ("data", 1073741824, 0),
}


@_entry("numeric")
def unit_convert(value: float, source: str, target: str) -> dict:
    """Convert compatible length, mass, time, temperature or data units; symbols are case-sensitive."""
    x = _finite(value)
    _need(source in _UNITS and target in _UNITS, "Unsupported unit.")
    dim, m, b = _UNITS[source]
    dim2, n, c = _UNITS[target]
    _need(dim == dim2, "Incompatible units.")
    return {"value": (x * m + b - c) / n, "unit": target}


@_entry("numeric")
def series_changes(values: list[float]) -> dict:
    """Compute adjacent changes and signed percent changes relative to the prior value; zero baselines yield null."""
    _need(type(values) is list and 2 <= len(values) <= 128, "Expected 2–128 values.")
    v = [_finite(x) for x in values]
    return {
        "delta": [y - x for x, y in zip(v, v[1:])],
        "percent": [100 * ((y - x) / x) if x != 0 else None for x, y in zip(v, v[1:])],
    }


@_entry("numeric")
def weighted_average(values: list[float], weights: list[float]) -> dict:
    """Calculate a nonnegative-weighted average with explicit validation of missing or zero weights."""
    _need(
        type(values) is list and type(weights) is list and 1 <= len(values) == len(weights) <= 1024,
        "Values and weights must have equal, nonzero length (up to 1024).",
    )
    v = [_finite(x) for x in values]
    w = [_finite(x) for x in weights]
    t = math.fsum(w)
    _need(min(w) >= 0 and t > 0, "Weights must be nonnegative and total above zero.")
    return {"average": math.fsum(x * (p / t) for x, p in zip(v, w)), "weight_sum": t}


def _day(s):
    s = _small(s, 10)
    _need(re.fullmatch(r"\d{4}-\d{2}-\d{2}", s), "Use YYYY-MM-DD.")
    return date.fromisoformat(s)


@_entry("calendar")
def date_offset(start: str, days: int) -> dict:
    """Add or subtract calendar days from an ISO date, crossing month/year boundaries."""
    _int(days, -36525, 36525)
    d = _day(start) + timedelta(days=days)
    return {"date": d.isoformat(), "iso_weekday": d.isoweekday()}


@_entry("calendar")
def date_span(start: str, end: str) -> dict:
    """For a half-open date interval [start,end), count elapsed days and Monday–Friday weekdays (no holidays)."""
    a, b = _day(start), _day(end)
    n = (b - a).days
    _need(n >= 0, "End precedes start.")
    q, r = divmod(n, 7)
    return {"days": n, "weekdays": q * 5 + sum((a.weekday() + i) % 7 < 5 for i in range(r))}


@_entry("calendar")
def iso_week_dates(year: int, week: int) -> dict:
    """Convert an ISO week-year and week number to its Monday and Sunday calendar dates."""
    _int(year, 1, 9999)
    _int(week, 1, 53)
    return {
        "monday": date.fromisocalendar(year, week, 1).isoformat(),
        "sunday": date.fromisocalendar(year, week, 7).isoformat(),
    }
