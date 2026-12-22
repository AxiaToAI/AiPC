"""Immutable public tool metadata for one fully registered MCP profile.

No request text, query strings, permissions, observations or tool results are
cached. Changes to tool visibility/risk belong to a newly constructed profile;
execution still passes through the normal live policy and panic checks.
"""
from __future__ import annotations

import json


class DiscoveryIndex:
    def __init__(self, catalog, enabled):
        # Pre-fold descriptions, sort, and partition once, rather than doing it
        # on every page/search. These records are not sent as tool definitions.
        self._rows = tuple(
            ((name, record["group"], record["risk"], enabled is None or name in enabled),
             (name + " " + record["description"]).casefold())
            for name, record in sorted(catalog.items())
        )
        self._descriptions = {name: record["description"] for name, record in catalog.items()}
        groups = {}
        for item in self._rows:
            groups.setdefault(item[0][1], []).append(item)
        self._groups = {name: tuple(rows) for name, rows in groups.items()}

    def page(self, query="", group="", start=0, limit=16, details=False):
        if (type(start) is not int or type(limit) is not int or type(details) is not bool
                or not isinstance(query, str) or not isinstance(group, str)
                or start < 0 or not 1 <= limit <= 25 or len(query) > 80 or len(group) > 24):
            return {"ok": False, "reason": "invalid_input"}
        rows = self._rows if not group else self._groups.get(group, ())
        needle = query.casefold()
        if needle:
            rows = tuple(item for item in rows if needle in item[1])
        size = len(rows)
        page = rows[start:start+limit]
        if details:
            items = [{"name": n, "group": g, "risk": r, "enabled": e,
                      "description": self._descriptions[n]} for (n,g,r,e),_ in page]
        else:
            items = [list(row) for row,_ in page]
        return {"ok": True, "total": size, "next": start+limit if start+limit<size else None,
                "items": items}


class SchemaByteCount:
    """Lazy count of registered input schemas, never of API request data.

    The AiPC registry is sealed before the server starts serving requests.
    Each create_server() constructs a fresh instance, including if its profile
    changes. Retry an unavailable SDK manager instead of caching an error.
    """
    def __init__(self, manager):
        self._manager = manager
        self._size = None

    def get(self):
        if self._size is not None:
            return self._size
        try:
            tools = self._manager().list_tools()
            size = sum(len(json.dumps(getattr(tool,"parameters",{}) or {},
                           ensure_ascii=False,separators=(",",":")).encode("utf-8"))
                       for tool in tools)
        except Exception:
            return None
        self._size = size
        return size
