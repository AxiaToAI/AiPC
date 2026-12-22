"""Protocol contract, not execution of model-generated examples or desktop actions."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import types as pytypes
from unittest.mock import patch

import pytest
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP
from aipc import server

REV="aipc://metadata/v1/schema-revision"
ROOT=Path(__file__).resolve().parents[1]


def test_frozen_profile_cached_only_for_transport():
    srv=server.create_server("minimal")
    async def verify():
        # No tool implementation is ever called by discovery.
        with patch.object(FastMCP,"list_tools",autospec=True,side_effect=FastMCP.list_tools) as original:
            first=await srv._fixed_wire_list()
            second=await srv._fixed_wire_list()
            assert first == second and original.call_count == 1
            first.clear()
            assert len(await srv._fixed_wire_list())==12
            public=await srv.list_tools()
            public[0].name="changed_in_test_only"
            item=next(row for row in public if row.name=="fs_read")
            item.inputSchema["properties"]["path"]["test_only_flag"]=True
            assert (await srv._fixed_wire_list())[0].name!="changed_in_test_only"
            frozen=next(row for row in await srv._fixed_wire_list() if row.name=="fs_read")
            assert "test_only_flag" not in frozen.inputSchema["properties"]["path"]
        a=await srv.public_schema_revision()
        a["sha256"]="changed"
        assert len((await srv.public_schema_revision())["sha256"])==64
    asyncio.run(verify())
    def harmless()->str:
        return "fixture"
    with pytest.raises(RuntimeError,match="fixed at launch"):
        srv.add_tool(harmless)
    with pytest.raises(RuntimeError,match="fixed at launch"):
        srv.remove_tool("aipc_status")


def test_compiler_binding_to_actual_profile_and_bad_ids(monkeypatch):
    s=server.create_server("minimal")
    seen=[]
    compiler=pytypes.ModuleType("aipc.prompt_profiles")
    def compile_prompt(model,host,profile,registered_tools):
        assert set(registered_tools) == server.profile_tools(profile)
        seen.append((model,host,profile))
        return {"text":"Test guidance for the actual profile."}
    compiler.compile_prompt=compile_prompt
    monkeypatch.setitem(sys.modules,"aipc.prompt_profiles",compiler)
    from aipc import config
    cfg=config.load_config()
    cfg["ui"].update(adaptive_model="test-model",adaptive_client="test-host")
    config.save_config(cfg)
    async def verify():
        r=await s.get_prompt("aipc_session",{})
        assert "actual profile" in r.messages[0].content.text
        await s.get_prompt("aipc_session",{"model":"demo-3.1","client":"host2"})
        await s.get_prompt("aipc_session",{"model":"\nprivate text\n","client":"×"*129})
    asyncio.run(verify())
    assert seen==[("test-model","test-host","minimal"),("demo-3.1","host2","minimal"),("auto","auto","minimal")]


def test_stdio_public_revision_matches_exact_151_and_20_tool_responses():
    # The real SDK validates the content, all 151 prior contracts and each
    # published name before we try a deliberately unknown field, never an action.
    ref=json.loads((ROOT/"docs/tool-contracts.json").read_text(encoding="utf-8"))
    byname={row["name"]:row["schema"] for row in ref}
    async def check(profile):
        params=StdioServerParameters(command=sys.executable,args=["-m","aipc","mcp","--profile",profile],
                                    env=dict(os.environ),cwd=str(ROOT))
        async with stdio_client(params) as pipes,ClientSession(*pipes) as session:
            handshake=await session.initialize()
            assert handshake.instructions==server.SERVER_INSTRUCTIONS
            assert any(str(record.uri)==REV for record in (await session.list_resources()).resources)
            prompts={p.name:p for p in (await session.list_prompts()).prompts}
            assert {"aipc_instructions","aipc_session"} <= set(prompts)
            assert [(a.name,a.required) for a in prompts["aipc_session"].arguments]==[("model",False),("client",False)]
            # Real compiler, opt-in and separate from initialize.instructions.
            guidance=await session.get_prompt("aipc_session",{"model":"unverified-placeholder","client":"unknown"})
            assert len(guidance.messages)==1
            advice=guidance.messages[0].content.text
            assert advice and "unverified-placeholder" not in advice
            # Force metadata resource first as well: helpers must not change first-list semantics.
            revision=json.loads((await session.read_resource(REV)).contents[0].text)
            tools=await session.list_tools()
            raw=tools.model_dump_json(by_alias=True,exclude_none=True).encode("utf-8")
            assert revision=={"format":1,"profile":profile,"tool_count":len(tools.tools),"list_result_utf8_bytes":len(raw),
                              "sha256":hashlib.sha256(raw).hexdigest()}
            assert len(tools.tools)=={"full":151,"compact":20}[profile]
            assert raw==(await session.list_tools()).model_dump_json(by_alias=True,exclude_none=True).encode("utf-8")
            for tool in tools.tools:
                assert tool.inputSchema==byname[tool.name]
                res=await session.call_tool(tool.name,{"not_a_real_field":1})
                assert res.isError and res.structuredContent["reason"]=="invalid_input"
                assert "not_a_real_field" not in str(res)
            return revision
    async def verify():
        a=await check("full")
        b=await check("compact")
        assert a["sha256"]!=b["sha256"]
    asyncio.run(asyncio.wait_for(verify(),60))



def test_all_bound_prompts_and_status_refer_only_to_advertised_tools():
    import re
    all_names={t["name"] for t in json.loads((ROOT/"docs/tool-contracts.json").read_text(encoding="utf-8"))}
    for profile in ("minimal","browser","compact","vision","workspace","developer","semantic","diagnostics"):
        enabled=server.profile_tools(profile)
        text=server._bound_prompt(enabled)
        assert not ((set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*",text)) & all_names) - enabled)
        assert "read-only" in text and "untrusted" in text and "authorized" in text
        assert ("tool_catalog" in text)==("tool_catalog" in enabled)
    assert server._bound_prompt(None)==server.SYSTEM_PROMPT
