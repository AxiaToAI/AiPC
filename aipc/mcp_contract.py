"""AiPC's offline MCP wire contract; no tool implementation, I/O or authorization lives here.

FastMCP 1.x deliberately coerces inputs. For local PC actions a typo must not
silently become a different request. Validate the public schema before calling
the normal tool manager; keep its single dispatch and native result conversion.
"""
from __future__ import annotations

import json
import math
import re
from mcp import types
from mcp.server.fastmcp import FastMCP

from .errors import err, unexpected_error

_SUPPORTED = {"boolean", "integer", "number", "string", "array"}
_ARRAY_LIMIT = 65536  # generous wire limit; individual operations may be more restrictive


def _matches(kind, value):
    if kind == "string":
        return type(value) is str
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        # JSON Schema considers 1.0 integral, but never true/false or "1".
        return type(value) is int or (type(value) is float and value.is_integer())
    if kind == "number":
        return type(value) is int or (type(value) is float and math.isfinite(value))
    return False


def _compile(schema):
    """Compile our fixed scalar/flat-array subset. A new unsupported shape fails at registration."""
    if schema.get("type") != "object":
        raise ValueError("AiPC expects named tool arguments")
    specs = {}
    for key, prop in schema["properties"].items():
        kind = prop.get("type")
        if kind not in _SUPPORTED:
            raise ValueError(f"Unsupported AiPC argument schema: {key}")
        item = prop.get("items", {}).get("type")
        if kind == "array":
            if item not in (_SUPPORTED - {"array"}):
                raise ValueError(f"Unsupported AiPC array schema: {key}")
            prop["maxItems"] = min(prop.get("maxItems", _ARRAY_LIMIT), _ARRAY_LIMIT)
        specs[key] = (kind, item, prop.get("maxItems", 0))
    required = tuple(schema.get("required", ()))
    if any(key not in specs for key in required):
        raise ValueError("Required argument absent from AiPC schema")
    schema["additionalProperties"] = False
    return specs, required


def _invalid(spec, arguments):
    fields, required = spec
    if not isinstance(arguments, dict):
        return "Arguments must be a JSON object."
    if len(arguments) > len(fields) or any(k not in fields for k in arguments):
        # Do not echo arbitrary unknown user-provided field names or values.
        return "Unknown argument. Use only the fields listed in the tool schema."
    for k in required:
        if k not in arguments:
            return f"Missing required argument: {k}."
    for k, v in arguments.items():
        kind, item, limit = fields[k]
        if kind == "array":
            if not isinstance(v, list) or len(v) > limit:
                return f"{k} must be a JSON array with at most {limit} items."
            if not all(_matches(item, x) for x in v):
                return f"{k} must contain only {item} values."
        elif not _matches(kind, v):
            return f"{k} must be a JSON {kind}."
    return None


def _wire_error(payload):
    return types.CallToolResult(isError=True, structuredContent=payload, content=[
        types.TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    ])


def _normalize(payload):
    """Retain safe structured failure metadata; never forward raw backend exception payloads."""
    from .audit import mask_secrets
    code=payload.get("reason")
    if not isinstance(code, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", code):
        code="error"
    # Generic backend exceptions historically returned raw OS/library messages,
    # sometimes containing URLs, file paths or complete arguments. Omit these.
    if code == "error":
        return err("error", "The operation did not complete successfully.",
                   "Check the current state before retrying; do not repeat actions blindly.")
    value=payload.get("error")
    # Keep useful tool-specific validation messages and upgrade legacy bare reasons.
    # Mask secrets before truncating so partial prefixes cannot escape a boundary.
    def clean(s, length):
        return " ".join(mask_secrets(s[:4096]).split())[:length] if isinstance(s,str) else ""
    message=clean(value, 360) or code.replace("_", " ").capitalize()+"."
    result=err(code, message, clean(payload.get("hint"), 220))
    for k in ("line", "column", "returncode", "exit_code"):
        if type(payload.get(k)) is int:
            result[k]=payload[k]
    if payload.get("valid") is False:
        result["valid"]=False
    return result


class ContractServer(FastMCP):
    """FastMCP with a typed, redacted error result for tool failures."""
    def freeze_contracts(self):
        self._aipc_contracts={
            t.name: _compile(t.parameters) for t in self._tool_manager.list_tools()
        }

        # Only the wire adapter reads this private lazy snapshot. Native SDK
        # validation/serialization and its per-tool registry are left intact;
        # Python callers of public list_tools() still get fresh SDK objects.
        self._wire_descriptors = None
        self._schema_descriptor = None
        self._mcp_server.list_tools()(self._fixed_wire_list)

    def add_tool(self, *args, **kwargs):
        if hasattr(self, "_aipc_contracts"):
            raise RuntimeError("AiPC profiles are fixed at launch; create a new server.")
        return super().add_tool(*args, **kwargs)

    def remove_tool(self, name):
        if hasattr(self, "_aipc_contracts"):
            raise RuntimeError("AiPC profiles are fixed at launch; create a new server.")
        return super().remove_tool(name)

    async def list_tools(self):
        # Public, in-process SDK callers may mutate nested JSON mappings.
        # Charge that isolation cost ONLY to callers that actually need copies,
        # not to every new MCP host on its first tools/list over stdio.
        rows = await super().list_tools()
        return [row.model_copy(deep=True) for row in rows] if hasattr(self, "_aipc_contracts") else rows

    async def _fixed_wire_list(self):
        # The tool manager and wire serializer are trusted local SDK internals.
        # Clients receive serialized data, never references to these objects.
        if self._wire_descriptors is None:
            self._wire_descriptors = tuple(await super().list_tools())
        return list(self._wire_descriptors)

    async def public_schema_revision(self):
        """Independent clients can compare this tiny resource before fetching schemas.

        Digest covers the complete canonical MCP Tool records, not a local
        authorization state, user query, request/response ID or tool result.
        It is a cache identity, not a software signature.
        """
        if self._schema_descriptor is None:
            import hashlib
            rows = await self._fixed_wire_list()
            body = types.ListToolsResult(tools=rows).model_dump_json(
                by_alias=True, exclude_none=True
            ).encode("utf-8")
            self._schema_descriptor = (len(rows), len(body), hashlib.sha256(body).hexdigest())
        count, size, revision = self._schema_descriptor
        return {"tool_count":count, "list_result_utf8_bytes":size, "sha256":revision}

    async def call_tool(self, name, arguments):
        spec = self._aipc_contracts.get(name)
        tool = self._tool_manager.get_tool(name) if spec is not None else None
        if tool is None:
            return _wire_error(err("not_available", "Tool not available in this profile.", "Use tools/list."))
        invalid = _invalid(spec, arguments)
        if invalid:
            return _wire_error(err("invalid_input", invalid))
        try:
            # Standard FastMCP's dispatch; never call the underlying Python tool
            # directly or retry. Split conversion only to distinguish an actual
            # error envelope from arbitrary JSON-looking untrusted text.
            raw = await self._tool_manager.call_tool(name, arguments, context=self.get_context(), convert_result=False)
            if isinstance(raw,dict) and raw.get("ok") is False:
                return _wire_error(_normalize(raw))
            return tool.fn_metadata.convert_result(raw)
        except Exception as exc:
            # Cancellation, KeyboardInterrupt and SystemExit are not swallowed.
            return _wire_error(unexpected_error(exc))
