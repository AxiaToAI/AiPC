"""Audit all 151 real MCP input/error contracts without running any desktop action.

A deliberately unknown argument is specified for each name: AiPC's strict public
contract must reject it BEFORE dispatch. Do not run against servers that coerce
or ignore unknown properties; this is not an end-to-end performance benchmark of
opening files, browsing, observing desktop/audio or changing anything on the PC.
"""
from __future__ import annotations
import argparse
import asyncio
from contextlib import AsyncExitStack
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
from time import perf_counter_ns
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

async def run(old,new,repeats):
    results={}
    with tempfile.TemporaryDirectory(prefix="aipc-contract-matrix-") as tmp,open(os.devnull,"w") as err:
        async with AsyncExitStack() as stack:
            sessions={}
            catalogs={}
            for tag,path in (("rounded",old),("adaptive",new)):
                home=Path(tmp)/tag
                home.mkdir()
                env={**os.environ,"AIPC_HOME":str(home/".aipc"),"HOME":str(home),"USERPROFILE":str(home),
                     "APPDATA":str(home),"LOCALAPPDATA":str(home),"PYTHONPATH":"","PYTHONDONTWRITEBYTECODE":"1"}
                p=StdioServerParameters(command=sys.executable,args=["-B","-m","aipc","mcp","--profile","full"],
                                        env=env,cwd=str(path))
                pipes=await stack.enter_async_context(stdio_client(p,errlog=err))
                sessions[tag]=c=await stack.enter_async_context(ClientSession(*pipes))
                await c.initialize()
                catalogs[tag]={t.name:t.inputSchema for t in (await c.list_tools()).tools}
                if len(catalogs[tag])!=151 or not all(s.get("additionalProperties") is False
                                                      and "fixture_unknown_field" not in s["properties"] for s in catalogs[tag].values()):
                    raise RuntimeError("Not a supported strict 151-tool AiPC checkout; no calls made")
            if catalogs["rounded"]!=catalogs["adaptive"]:raise RuntimeError("Schemas differ; no calls made")
            for n in range(repeats+1):
                names=sorted(catalogs["rounded"],reverse=bool(n%2))
                for i,name in enumerate(names):
                    record=results.setdefault(name,{"rounded":[],"adaptive":[]})
                    for tag in (("rounded","adaptive") if (i+n)%2==0 else ("adaptive","rounded")):
                        start=perf_counter_ns()
                        res=await sessions[tag].call_tool(name,{"fixture_unknown_field":1})
                        dt=(perf_counter_ns()-start)/1e6
                        if not res.isError or res.structuredContent.get("reason")!="invalid_input":
                            raise AssertionError(tag+":"+name)
                        if n:record[tag].append(dt)
    records=[]
    for name,row in sorted(results.items()):
        stats={k:{"median_ms":round(statistics.median(v),3),"p95_ms":round(sorted(v)[math.ceil(.95*len(v))-1],3)} for k,v in row.items()}
        a=stats["adaptive"]["median_ms"]; b=stats["rounded"]["median_ms"]
        records.append({"tool":name,"input_schema_identical":True,"unknown_arg_rejected":True,
                        **stats,"median_change_percent":round((a/b-1)*100,2)})
    return {"scenario":"invalid input rejected before execution; not actual tool runtime",
            "samples_per_tool_per_revision":repeats,"schema_count":len(records),"tools":records}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounded",type=Path,required=True)
    p.add_argument("--adaptive",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--repeats",type=int,default=12)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not 3<=a.repeats<=100:p.error("repeats must be 3..100")
    report=asyncio.run(run(a.rounded.resolve(),a.adaptive.resolve(),a.repeats))
    a.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(f"{len(report['tools'])} strict schemas compared, {a.repeats} samples per tool/revision.")

