"""Public contract and transport checks. Never execute published examples or model text."""
import asyncio
import json
import os
from pathlib import Path
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aipc import server, policy
from aipc.errors import unexpected_error
from aipc.mcp_contract import _compile, _invalid, _normalize

ROOT = Path(__file__).resolve().parents[1]


def test_all_151_contracts_match_published_examples_risks_and_profiles():
    s = server.create_server("full")
    tools = {t.name:t for t in s._tool_manager.list_tools()}
    manifest = json.loads((ROOT / "aipc/tools.json").read_text())
    reference = json.loads((ROOT / "docs/tool-contracts.json").read_text())
    metadata = {t["name"]:t for t in manifest["tools"]}
    assert len(reference) == len(metadata) == len(tools) == 151
    assert {row["name"] for row in reference} == set(tools) == set(metadata)
    active = {p:server.profile_tools(p) for p in ("minimal","browser","compact","vision","workspace","developer","semantic","diagnostics")}
    for row in reference:
        name = row["name"]
        assert row["schema"] == tools[name].parameters
        assert set(row["schema"]["properties"]) == set(metadata[name]["args"])
        assert metadata[name]["risk"] == row["risk"] == policy.risk_of(name)
        assert _invalid(s._aipc_contracts[name], row["example"]) is None
        assert {"full"} | {n for n, names in active.items() if name in names} == set(row["profiles"])


@pytest.mark.parametrize("value", [True, "2", None, {}, [], 3.14])
def test_integer_rejects_non_integer_values(value):
    shape = _compile({"type":"object","properties":{"limit":{"type":"integer"}}})
    assert _invalid(shape, {"limit":value})
    assert _invalid(shape, {"limit":2}) is None
    assert _invalid(shape, {"limit":2.0}) is None


def test_private_exception_details_never_escape_or_echo_unrecognized_input():
    marker = "fixture-private-fragment"
    for exc in (RuntimeError(marker),FileNotFoundError(marker),PermissionError(marker),TimeoutError(marker),OSError(marker)):
        res = unexpected_error(exc)
        assert res["ok"] is False and marker not in str(res)
    assert marker not in str(_normalize({"ok":False,"reason":"error","error":marker,"trace":marker}))
    assert marker not in str(_invalid(_compile({"type":"object","properties":{}}), {marker:1}))


def test_stdio_public_contract_and_real_action_denied_without_mutation(tmp_path):
    from aipc.config import load_config, save_config
    cfg=load_config()
    cfg["mode"]="read-only"
    save_config(cfg)
    async def scenario():
        p=StdioServerParameters(command=sys.executable,args=["-m","aipc","mcp","--profile","full"],
            env=dict(os.environ),cwd=str(ROOT))
        async with stdio_client(p) as (read,write):
            async with ClientSession(read,write) as s:
                await s.initialize()
                listing=await s.list_tools()
                assert len(listing.tools)==151
                assert all(t.inputSchema["additionalProperties"] is False for t in listing.tools)
                good=await s.call_tool("python_syntax",{"source":"x = 1"})
                assert not good.isError and (good.structuredContent or json.loads(good.content[0].text))["valid"] is True
                cases = [
                    ("python_syntax",{}, "invalid_input"),
                    ("python_syntax",{"source":"x=1", "fixture-private-fragment":5}, "invalid_input"),
                    ("tool_catalog",{"limit":True}, "invalid_input"),
                    ("number_summary",{"values":[1, "2"]}, "invalid_input"),
                    ("nothing_here",{}, "not_available"),
                    ("python_syntax",{"source":"if True"}, "invalid_input"),
                    ("tool_help",{"name":"not-a-tool"}, "not_found"),
                ]
                for name,args,reason in cases:
                    res=await s.call_tool(name,args)
                    payload=res.structuredContent
                    assert res.isError and payload["reason"]==reason and payload["error"]
                    assert json.loads(res.content[0].text)==payload
                    assert "fixture-private-fragment" not in str(res)
                    if name=="python_syntax" and args.get("source")=="if True":
                        assert payload["valid"] is False and payload["line"]==1
                path=tmp_path/"would_only_exist_if_executed"
                denied=await s.call_tool("fs_mkdir",{"path":str(path)})
                assert denied.isError and denied.structuredContent["reason"]=="denied"
                assert not path.exists()
                last=await s.call_tool("tool_context_size",{"text":"é"})
                assert not last.isError and (last.structuredContent or json.loads(last.content[0].text))["text_bytes"]==2
    asyncio.run(asyncio.wait_for(scenario(),timeout=30))


def test_valid_call_dispatched_once_and_invalid_call_never_dispatched():
    from aipc.mcp_contract import ContractServer
    s=ContractServer("AiPC synthetic")
    seen=[]
    @s.tool()
    def example(limit:int) -> dict:
        seen.append(limit)
        return {"ok":True, "value":'{"ok":false,"error":"ordinary test fixture text"}'}
    s.freeze_contracts()
    async def verify():
        assert (await s.call_tool("example",{"limit":True})).isError
        assert (await s.call_tool("example",{"limit":"1"})).isError
        assert seen==[]
        value=await s.call_tool("example",{"limit":1})
        assert seen==[1] and "ordinary test fixture text" in str(value)
    asyncio.run(verify())


def test_error_from_sdk_validation_never_echoes_request():
    from aipc.mcp_contract import ContractServer
    s=ContractServer("AiPC synthetic")
    @s.tool()
    def example(source:str)->dict:
        raise RuntimeError(source)
    s.freeze_contracts()
    res=asyncio.run(s.call_tool("example",{"source":"fixture-private-fragment"}))
    assert res.isError and res.structuredContent["reason"]=="error"
    assert "fixture-private-fragment" not in str(res)
