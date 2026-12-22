"""Tokenize the PUBLIC MCP catalog locally, not prompts, home files, or model API calls.

Optional QA-only dependency: tiktoken. The first run may download official encoding
tables; do not install tiktoken in AiPC or promise provider billing counts based on
this. For offline use pre-populate TIKTOKEN_CACHE_DIR with hash-verified tables.
Use --checkout to measure a trusted older version's public tools/list over stdio.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from importlib.metadata import version
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def run(checkout, profiles, encodings):
    result={}
    with tempfile.TemporaryDirectory(prefix="aipc-token-public-qa-") as root,open(os.devnull,"w") as err:
        for profile in profiles:
            home=Path(root)/profile
            home.mkdir()
            env={**os.environ,"AIPC_HOME":str(home/".aipc"),"USERPROFILE":str(home),"HOME":str(home),
                 "APPDATA":str(home/"Roaming"),"LOCALAPPDATA":str(home/"Local"),
                 "PYTHONPATH":"","PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1"}
            p=StdioServerParameters(command=sys.executable,args=["-B","-m","aipc","mcp","--profile",profile],
                                    env=env,cwd=str(checkout))
            async with stdio_client(p,errlog=err) as pipes,ClientSession(*pipes) as session:
                await session.initialize()
                def measure(res):
                    txt=res.model_dump_json(by_alias=True,exclude_none=True)
                    return {"utf8_bytes":len(txt.encode("utf-8")),**{
                        enc.name:len(enc.encode_ordinary(txt)) for enc in encodings}}
                result[profile]={"list_tools":measure(await session.list_tools())}
                rev="aipc://metadata/v1/schema-revision"
                if rev in {str(x.uri) for x in (await session.list_resources()).resources}:
                    result[profile]["revision"]=measure(await session.read_resource(rev))
    return {"tiktoken":version("tiktoken"),"definition":"MCP result as compact JSON, excl JSON-RPC envelope/model template; not billed tokens.",
            "counts":result}

if __name__=="__main__":
    import tiktoken
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkout",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--profile",action="append")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    enc=[tiktoken.get_encoding(n) for n in ("o200k_base","cl100k_base")]
    data=asyncio.run(run(a.checkout,a.profile or ["full","compact","minimal"],enc))
    raw=json.dumps(data,indent=2)
    if a.output:a.output.write_text(raw+"\n",encoding="utf-8")
    print(raw)

