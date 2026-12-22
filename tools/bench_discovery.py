"""Time actual read-only discovery calls over MCP stdio; no desktop or network.

    python -m tools.bench_discovery
    python -m tools.bench_discovery --baseline-checkout /path/to/previous/AiPC

Use only a trusted local source checkout for each revision. Both children
start "python -m aipc mcp --profile full" in temporary home directories under
the standard rate limits. No discovery, policy or audit results are bypassed.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import AsyncExitStack
import importlib.metadata
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(current, baseline=None):
    roots = [("current",current)] if baseline is None else [("baseline",baseline),("current",current)]
    with tempfile.TemporaryDirectory() as tmp, open(os.devnull,"w") as err:
        async with AsyncExitStack() as stack:
            sessions, records = {}, {}
            for tag, checkout in roots:
                home = Path(tmp)/tag
                home.mkdir()
                params = StdioServerParameters(command=sys.executable,args=["-m","aipc","mcp","--profile","full"],
                           env={**os.environ,"AIPC_HOME":str(home/"config"),"HOME":str(home),"USERPROFILE":str(home)},
                           cwd=str(checkout))
                start = time.perf_counter()
                rd,wr = await stack.enter_async_context(stdio_client(params,errlog=err))
                client = await stack.enter_async_context(ClientSession(rd,wr))
                await client.initialize()
                init = 1000*(time.perf_counter()-start)
                tools=(await client.list_tools()).tools
                schema={t.name:t.inputSchema for t in tools}
                sessions[tag] = (client, "details" in schema["tool_catalog"]["properties"])
                records[tag] = {"initialize_ms":round(init,2),"tools":len(tools),"context":[],
                                "profiles":[],"5_tool_descriptions":[],"calls_per_description_page":None}

            async def call(client, name, params):
                result=await client.call_tool(name,params)
                if result.isError:
                    raise RuntimeError(f"MCP {name} error")
                val=result.structuredContent or json.loads(result.content[0].text)
                if not val.get("ok"):
                    raise RuntimeError(f"{name}: {val.get('reason')}")
                return val

            descriptions = {}
            for i in range(10):
                for tag, _ in (roots if i%2==0 else roots[::-1]):
                    client, batched = sessions[tag]
                    rec=records[tag]
                    before=time.perf_counter()
                    data=await call(client,"tool_context_size",{"text":"ÉЖa"})
                    t1=time.perf_counter()
                    await call(client,"tool_profiles",{})
                    t2=time.perf_counter()
                    opts={"query":"window","limit":5}
                    if batched:
                        items=(await call(client,"tool_catalog",{**opts,"details":True}))["items"]
                        n_calls=1
                    else:
                        page=(await call(client,"tool_catalog",opts))["items"]
                        items=[]
                        for row in page:
                            result=await call(client,"tool_help",{"name":row[0]})
                            items.append({k:v for k,v in result.items() if k != "ok"})
                        n_calls=1+len(page)
                    t3=time.perf_counter()
                    descriptions[tag]=items
                    if i: # one discarded warmup per session
                        rec["context"].append((t1-before)*1000)
                        rec["profiles"].append((t2-t1)*1000)
                        rec["5_tool_descriptions"].append((t3-t2)*1000)
                    assert data["text_bytes"]==5 and len(items)==5
                    rec["calls_per_description_page"]=n_calls
            if len(descriptions)==2 and descriptions["current"]!=descriptions["baseline"]:
                raise RuntimeError("The chosen five descriptions differ across revisions; timings are not like-for-like")
            for r in records.values():
                for field in ("context","profiles","5_tool_descriptions"):
                    r[field+"_median_ms"]=round(statistics.median(r.pop(field)),3)
            return {"sdk":importlib.metadata.version("mcp"),"warm_samples":9,"results":records}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-checkout",type=Path)
    args=parser.parse_args()
    res=asyncio.run(asyncio.wait_for(run(Path(__file__).resolve().parents[1],args.baseline_checkout),90))
    print(json.dumps(res,indent=2))
