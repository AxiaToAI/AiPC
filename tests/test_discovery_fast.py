"""Contract checks for a per-profile metadata snapshot (no live controls)."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

from aipc.discovery_fast import DiscoveryIndex, SchemaByteCount


class DiscoveryTests(unittest.TestCase):
    def test_limit_order_search_group_and_query_do_not_change_catalog(self):
        names = {"z_tool":("v","read","Straße and circles"),"a_tool":("w","mutate","Work"),
                 "m_tool":("v","interact","STRASSE English")}
        catalog = {n:{"group":g, "risk":r, "description":d} for n,(g,r,d) in names.items()}
        index = DiscoveryIndex(catalog,{"a_tool","z_tool"})
        expected = [["m_tool","v","interact",False],["z_tool","v","read",True]]
        self.assertEqual(index.page("strasse", "v")["items"], expected)
        detail = index.page("strasse", "v", limit=1, details=True)
        self.assertEqual(detail["items"], [{"name":"m_tool","group":"v","risk":"interact",
                            "description":"STRASSE English","enabled":False}])
        self.assertEqual(index.page("strasse", "v", 0, 1)["next"], 1)
        self.assertIsNone(index.page("strasse", "v", 1, 1)["next"])
        self.assertEqual(index.page(start=400)["items"], [])
        self.assertEqual(index.page(group="V")["total"], 0)
        index.page()["items"][0][0] = "modified by caller"
        self.assertEqual(index.page()["items"][0][0],"a_tool")
        for kwargs in ({"query":"x"*81},{"group":"x"*25},{"limit":0},{"limit":26},{"start":-1},
                       {"start":None},{"details":"yes"},{"query":False},{"limit":True}):
            self.assertEqual(index.page(**kwargs), {"ok":False,"reason":"invalid_input"})

    def test_schema_metadata_encoded_once_per_instance_retry_failures(self):
        class Fake:
            calls = 0
            def list_tools(self):
                self.calls += 1
                if self.calls == 1: raise RuntimeError("unavailable")
                return [SimpleNamespace(parameters={"title":"Δé"}),SimpleNamespace(parameters={})]
        fake = Fake()
        cache = SchemaByteCount(lambda:fake)
        self.assertIsNone(cache.get())
        correct = len('{"title":"Δé"}{}'.encode())
        self.assertEqual(cache.get(), correct)
        self.assertEqual(cache.get(), correct)
        self.assertEqual(fake.calls, 2)
        self.assertEqual(SchemaByteCount(lambda: SimpleNamespace(list_tools=lambda:[])).get(), 0)

    def test_real_stdio_profiles_utf8_and_panic_after_warming(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def run(home, profile):
            cfg = Path(home) / profile
            params = StdioServerParameters(command=sys.executable,args=["-m","aipc","mcp","--profile",profile],
                        env={**os.environ,"AIPC_HOME":str(cfg)},cwd=str(Path(__file__).resolve().parents[1]))
            with open(os.devnull,"w") as err:
                async with stdio_client(params,errlog=err) as (read,write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        listing = (await session.list_tools()).tools
                        correct = sum(len(json.dumps(x.inputSchema,ensure_ascii=False,separators=(",",":")).encode()) for x in listing)
                        async def call(name, kwargs, *, expect_error=False):
                            r=await session.call_tool(name,kwargs)
                            self.assertEqual(r.isError, expect_error)
                            return r.structuredContent or json.loads(r.content[0].text)
                        for text in ("a","ÉЖa"):
                            result = await call("tool_context_size",{"text":text})
                            self.assertEqual(result["text_bytes"],len(text.encode()))
                            self.assertEqual(result["schema_bytes"],correct)
                        first=await call("tool_catalog",{"query":"window","limit":5})
                        self.assertTrue(first["items"])
                        self.assertEqual(first,await call("tool_catalog",{"query":"WINDOW","limit":5}))
                        detailed=await call("tool_catalog",{"query":"window","limit":5,"details":True})
                        self.assertEqual(detailed["total"],first["total"])
                        for row in detailed["items"]:
                            one=await call("tool_help",{"name":row["name"]})
                            self.assertEqual(row,{k:v for k,v in one.items() if k != "ok"})
                        invalid = await call("tool_catalog",{"limit":26}, expect_error=True)
                        self.assertFalse(invalid["ok"])
                        self.assertEqual(invalid["reason"],"invalid_input")
                        profiles=await call("tool_profiles",{})
                        self.assertIn({"name":profile,"tools":len(listing)}, profiles["profiles"])
                        # Even a hot metadata result must pass the live kill switch.
                        cfg.mkdir(parents=True,exist_ok=True)
                        (cfg/"panic").write_text("test-only",encoding="utf-8")
                        self.assertFalse((await call("tool_context_size",{"text":"a"}, expect_error=True))["ok"])
                        return correct
        async def main(home):
            full=await run(home,"full")
            compact=await run(home,"compact")
            self.assertGreater(full,compact)
        with tempfile.TemporaryDirectory() as h:
            asyncio.run(asyncio.wait_for(main(h),40))


if __name__ == "__main__":
    unittest.main()
