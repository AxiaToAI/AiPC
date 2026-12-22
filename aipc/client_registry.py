"""Offline client metadata and inert least-privilege stdio configuration previews.

Nothing in this module detects installed software, opens a local configuration,
launches a host, or changes an AiPC permission. See docs/client-compatibility.md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from functools import lru_cache
from importlib.resources import files
from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal, TypedDict


class ClientRow(TypedDict):
    id: str
    name: str
    kind: Literal["ide", "cli", "extension", "desktop", "framework", "cloud"]
    status: Literal["verified-config", "documented", "discovered"]
    lifecycle: Literal["current", "legacy", "archived", "unverified"]
    hosts: list[str]
    aliases: list[str]
    transports: list[str]
    docs_url: str
    template: str | None
    config_location: str | None
    notes: str


TEMPLATES = frozenset({"simple", "mcp-stdio", "copilot-local", "servers-stdio", "zed", "amp",
                       "opencode", "kilo", "codex-toml", "vibe-toml"})
SAFE_PROFILES = ("workspace", "developer")
_SHORT = ("id", "name", "kind", "status", "hosts", "transports", "lifecycle")


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", unicodedata.normalize("NFKC", s).casefold()).split())


def _clean(value: object, max_len: int) -> bool:
    return isinstance(value, str) and len(value) <= max_len and all(c.isprintable() for c in value)


def _public(row: ClientRow, keys) -> dict:
    return {k: list(row[k]) if isinstance(row[k], list) else row[k] for k in keys}


@lru_cache(maxsize=1)
def _load():
    # Only an immutable application resource; never a registry path from a request.
    data = json.loads(files("aipc").joinpath("client_registry.json").read_text(encoding="utf-8"))
    rows = data["clients"]
    if data["schema_version"] != 1 or not isinstance(rows, list) or not 1 <= len(rows) <= 512:
        raise ValueError("Invalid client catalog")
    index = {}
    search = []
    ids = set()
    for row in rows:
        ident = row["id"]
        template = row["template"]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", ident) or ident in ids
                or row["kind"] not in ("ide", "extension", "cli", "desktop", "framework", "cloud")
                or row["status"] not in ("verified-config", "documented", "discovered")
                or row["lifecycle"] not in ("current", "legacy", "archived", "unverified")
                or not row["docs_url"].startswith("https://")
                or (template is not None and (template not in TEMPLATES or "stdio" not in row["transports"]))
                or ((row["status"] == "verified-config") != (template is not None))
                or (template and not row["config_location"])):
            raise ValueError("Invalid client definition")
        if any(not isinstance(row[k], list) or not all(_clean(v, 120) for v in row[k])
               for k in ("aliases", "hosts", "transports")):
            raise ValueError("Invalid client field")
        ids.add(ident)
        names = [_norm(s) for s in (ident, row["name"], *row["aliases"])]
        for alias in names:
            if not alias or (alias in index and index[alias]["id"] != ident):
                raise ValueError("Ambiguous client alias")
            index[alias] = row
        search.append((" | ".join((*names, row["kind"], *(_norm(h) for h in row["hosts"]))), row))
    return index, tuple(search), data["reviewed_on"]


_CATALOG_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError)


def list_clients(query: str = "", *, limit: int = 20, offset: int = 0) -> dict:
    """Page metadata only; zero installation probes, no config reads and no prompts."""
    if (not _clean(query, 96) or type(limit) is not int or not 1 <= limit <= 50
            or type(offset) is not int or not 0 <= offset <= 1_000_000):
        return {"ok": False, "reason": "invalid_page", "total": 0, "items": [], "next_offset": None}
    try:
        _, search, _ = _load()
    except _CATALOG_ERRORS:
        return {"ok": False, "reason": "catalog_unavailable", "total": 0, "items": [], "next_offset": None}
    terms = _norm(query).split()
    found = search
    for term in terms:
        found = [row for row in found if term in row[0]]
        if not found:
            break
    end = offset + limit
    return {"ok": True, "total": len(found), "items": [_public(r, _SHORT) for _, r in found[offset:end]],
            "next_offset": end if end < len(found) else None}


def client_info(client: str) -> dict:
    """Exact ID/name/alias only. Membership is not a detection of a running host."""
    if not _clean(client, 120) or not client.strip():
        return {"ok": False, "reason": "unknown_client"}
    try:
        index, _, day = _load()
    except _CATALOG_ERRORS:
        return {"ok": False, "reason": "catalog_unavailable"}
    row = index.get(_norm(client))
    if row is None:
        return {"ok": False, "reason": "unknown_client"}
    return {"ok": True, **_public(row, (k for k in row if k != "template")), "reviewed_on": day,
            "runtime_verified": False, "preview_available": row["template"] is not None}


def _command(value: str) -> bool:
    # No shell fragments, variable expansion, remote/UNC paths, wrappers, args
    # or substitutions. Never resolve a user path; constructing a preview is inert.
    if not _clean(value, 1024) or value != value.strip() or not value:
        return False
    if value in ("aipc", "aipc.exe"):
        return True
    if any(c in value for c in "$%{}<>|&;*" + chr(96) + '?!\"') or value.startswith(("\\\\", "//")):
        return False
    win = bool(re.match(r"^[A-Za-z]:[\\/]", value))
    if not win and (not value.startswith("/") or "\\" in value):
        return False
    raw = value[3:] if win else value[1:]
    parts = re.split(r"[\\/]" if win else "/", raw)
    if ":" in raw or any(p in ("", ".", "..") or p.endswith((" ", ".")) for p in parts):
        return False
    if win and any(re.fullmatch(r"(?i)(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", p) for p in parts):
        return False
    path = PureWindowsPath(value) if win else PurePosixPath(value)
    return bool(path.is_absolute() and re.fullmatch(r"(?i)aipc(?:-core(?:\.exe)?|\.exe|_win_[0-9]+(?:\.[0-9]+){1,3}\.exe)?", path.name))


def _snippet(template: str, cmd: str, args: list[str]) -> tuple[str, str]:
    def j(o):
        return json.dumps(o, ensure_ascii=False)
    if template == "codex-toml":
        return "toml", f"[mcp_servers.aipc]\ncommand = {j(cmd)}\nargs = {j(args)}\n"
    if template == "vibe-toml":
        return "toml", (f'[[mcp_servers]]\nname = "aipc"\ntransport = "stdio"\n'
                        f"command = {j(cmd)}\nargs = {j(args)}\n")
    spec = {"command": cmd, "args": args}
    if template in ("simple", "mcp-stdio", "copilot-local", "servers-stdio"):
        if template != "simple":
            spec["type"] = "local" if template == "copilot-local" else "stdio"
        root = "servers" if template == "servers-stdio" else "mcpServers"
        doc = {root: {"aipc": spec}}
    elif template in ("zed", "amp"):
        doc = {"context_servers" if template == "zed" else "amp.mcpServers": {"aipc": spec}}
    elif template in ("opencode", "kilo"):
        entry = {"type": "local", "command": [cmd, *args]}
        if template == "kilo":
            # The user must choose to install/activate this preview themselves.
            entry["enabled"] = True
        servers = {"aipc": entry}
        doc = {"mcp": {"servers": servers} if template == "opencode" else servers}
    else:
        raise ValueError("Unknown schema")
    return "json", json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def preview_client_config(client: str, *, executable: str | None = None, profile: str = "workspace") -> dict:
    """Pure preview for local AiPC only. Never opens, merges, writes or activates config."""
    reply = {"ok": False, "writes_files": False}
    if profile not in SAFE_PROFILES:
        return {**reply, "reason": "unsupported_profile"}
    args = ["mcp", "--profile", profile]
    if executable is None:
        from .desktop_v12 import mcp_command
        try:
            executable, resolved_args = mcp_command(profile)
        except (OSError, ValueError):
            return {**reply, "reason": "aipc_core_unavailable"}
        if getattr(sys, "frozen", False):
            if not _command(executable) or resolved_args != args:
                return {**reply, "reason": "aipc_core_unavailable"}
        elif executable != sys.executable or resolved_args != ["-m", "aipc", *args]:
            return {**reply, "reason": "aipc_core_unavailable"}
        args = resolved_args
    elif not _command(executable):
        return {**reply, "reason": "invalid_aipc_executable"}
    details = client_info(client)
    if details.get("reason") == "catalog_unavailable":
        return {**reply, "reason": "catalog_unavailable"}
    if details.get("kind") == "cloud" and not details["preview_available"]:
        return {**reply, "reason": "no_verified_template",
                "note": "Hosted client. No local stdio connection, shared file, public server or tunnel is generated."}
    if not details["ok"] or not details["preview_available"]:
        return {**reply, "reason": "unknown_client" if not details["ok"] else "no_verified_template",
                "manual": {"transport": "stdio", "command": executable, "args": args},
                "note": "Informational only. Confirm that your local host supports stdio; no client configuration was generated."}
    row = _load()[0][_norm(details["id"])]
    fmt, text = _snippet(row["template"], executable, args)
    return {"ok": True, "client_id": row["id"], "format": fmt, "config_location": row["config_location"],
            "text": text, "profile": profile, "transport": "stdio", "writes_files": False,
            "runtime_verified": False}


def _main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    browse = sub.add_parser("list"); browse.add_argument("query", nargs="?", default="")
    browse.add_argument("--limit", type=int, default=20); browse.add_argument("--offset", type=int, default=0)
    info = sub.add_parser("show"); info.add_argument("client")
    preview = sub.add_parser("preview"); preview.add_argument("client")
    preview.add_argument("--executable"); preview.add_argument("--profile", default="workspace", choices=SAFE_PROFILES)
    a = cli.parse_args(argv)
    if a.action == "list": result = list_clients(a.query, limit=a.limit, offset=a.offset)
    elif a.action == "show": result = client_info(a.client)
    else: result = preview_client_config(a.client, executable=a.executable, profile=a.profile)
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(_main())
