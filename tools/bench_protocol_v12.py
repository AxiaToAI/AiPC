"""Measure MCP stdio metadata on trusted checkouts, never desktop tools or network.

python tools/bench_protocol_v12.py --test rounded=C:/project --test adaptive=C:/new --repeat 6 --output measurements.json

Cold = first request of a fresh server process; does not flush the Windows/OS cache.
Client-side wall time includes SDK validation, serialization and stdio transport. The
serialized UTF-8 bytes exclude JSON-RPC envelope/framing; they are not token counts.
"""
import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
from time import perf_counter
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from importlib.metadata import version


def summary(samples):
    if not samples:
        return None
    samples=sorted(samples)
    return {"n":len(samples),"median_ms":round(statistics.median(samples),3),
            "p95_ms":round(samples[max(0,math.ceil(.95*len(samples))-1)],3)}


async def round_trip(callback):
    t=perf_counter()
    res=await callback()
    ms=(perf_counter()-t)*1000
    return ms, res


def payload_bytes(res):
    return res.model_dump_json(by_alias=True, exclude_none=True).encode("utf-8")


async def measure(checkout, profile, home, iterations):
    home.mkdir()
    def subfolder(k):
        p=home/k
        p.mkdir(parents=True,exist_ok=True)
        return str(p)
    env={**os.environ,"AIPC_HOME":subfolder("config"),"HOME":str(home),"USERPROFILE":str(home),
         "APPDATA":subfolder("roaming"),"LOCALAPPDATA":subfolder("local"),"TMP":subfolder("temp"),"TEMP":subfolder("temp"),
         "PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1","PYTHONPATH":""}
    params=StdioServerParameters(command=sys.executable,args=["-B","-m","aipc","mcp","--profile",profile],
                                cwd=str(checkout),env=env)
    timings={}
    def add(key,ms):
        timings.setdefault(key,[]).append(ms)
    async def req(client,name,**kwargs):
        res=await client.call_tool(name,kwargs)
        if res.isError: raise RuntimeError(f"{name}: {res.structuredContent}")
        return res
    start=perf_counter()
    with open(os.devnull,"w") as err:
        async with stdio_client(params,errlog=err) as pipes, ClientSession(*pipes) as c:
            await c.initialize()
            add("process_and_initialize",(perf_counter()-start)*1000)
            t,listing=await round_trip(c.list_tools)
            add("tools_list_first",t)
            names={tool.name for tool in listing.tools}
            if profile=="minimal" and len(names)!=12: raise AssertionError(len(names))
            raw=payload_bytes(listing)
            meta={"tools":len(names),"tools_list_bytes":len(raw),"tools_list_sha256":hashlib.sha256(raw).hexdigest(),
                  "input_schema_bytes":sum(len(json.dumps(tool.inputSchema,ensure_ascii=False,separators=(",",":")).encode()) for tool in listing.tools),
                  "description_bytes":sum(len((tool.description or '').encode()) for tool in listing.tools)}
            revision="aipc://metadata/v1/schema-revision"
            published={str(r.uri) for r in (await c.list_resources()).resources}
            for i in range(iterations+1):
                # Alternation also ensures normal safety rate and repeat limits are respected.
                for field,cb in (
                    ("tools_list_warm", c.list_tools),("prompts_list", c.list_prompts),
                    ("check_schema_revision",lambda:c.read_resource(revision)),
                    ("status",lambda:req(c,"aipc_status")),
                    ("catalog_read",lambda:req(c,"tool_catalog",query="window",limit=5,details=True)),
                    ("safe_syntax",lambda:req(c,"python_syntax",source=f"x = {i}")),
                ):
                    if field=="check_schema_revision" and revision not in published: continue
                    if field=="catalog_read" and "tool_catalog" not in names: continue
                    if field=="safe_syntax" and "python_syntax" not in names: continue
                    dt,res=await round_trip(cb)
                    if i: add(field, dt)
                    if field=="check_schema_revision":
                        check=json.loads(res.contents[0].text)
                        if check["sha256"] != meta["tools_list_sha256"]: raise AssertionError("wrong fingerprint")
                        meta["revision_response_bytes"]=len(payload_bytes(res))
                    if field=="tools_list_warm" and payload_bytes(res)!=raw: raise AssertionError("Schemas changed")
                    if field=="safe_syntax" and not (res.structuredContent or json.loads(res.content[0].text)).get("valid"): raise AssertionError("syntax")
                    if field=="catalog_read" and len((res.structuredContent or json.loads(res.content[0].text)).get("items",()))!=5: raise AssertionError("catalog")
            return timings,meta


async def run(tests,profiles,repeat,iterations):
    results={}
    with tempfile.TemporaryDirectory(prefix="aipc-protocol-bench-") as tmp:
        cases=[(tag,path,profile) for tag,path in tests for profile in profiles if not(tag=="v1.1.1" and profile=="compact")]
        for i in range(repeat):
            # Paired mirrored order reduces sensitivity to thermal/antivirus/startup effects.
            for j,(tag,path,profile) in enumerate(cases if not i%2 else reversed(cases)):
                key=tag+"::"+profile
                stats,meta=await measure(path,profile,Path(tmp)/f"{i}-{j}",iterations)
                row=results.setdefault(key,{"meta":meta,"samples":{}})
                if row["meta"]!=meta: raise AssertionError(f"Unstable published schema: {key}")
                for k,v in stats.items():row["samples"].setdefault(k,[]).extend(v)
                print(f"{i+1}/{repeat} {key} {len(meta)} fields", file=sys.stderr,flush=True)
    for row in results.values():row["summary"]={k:summary(v) for k,v in row.pop("samples").items()}
    return {"sdk":version("mcp"),"python":sys.version.split()[0],"measurement":"fresh process / warm OS cache; bytes not tokens",
            "results":results}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--test",action="append",required=True)
    ap.add_argument("--profile",action="append",dest="profiles")
    ap.add_argument("--repeat",type=int,default=5)
    ap.add_argument("--iterations",type=int,default=8)
    ap.add_argument("--output",type=Path)
    args=ap.parse_args()
    if not(1<=args.repeat<=50 and 1<=args.iterations<=8):ap.error("repeat 1..50, iterations 1..8 (default loop guard)")
    tests=[(t.split("=",1)[0],Path(t.split("=",1)[1]).resolve()) for t in args.test]
    result=asyncio.run(run(tests,args.profiles or ["full","minimal","compact"],args.repeat,args.iterations))
    report=json.dumps(result,indent=2)
    if args.output:args.output.write_text(report+"\n",encoding="utf-8")
    print(report)

