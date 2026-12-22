"""Actual SDK MCP stdio read-only filesystem fixture comparisons, no actual user files."""
import argparse,asyncio,json,os,sys,tempfile,statistics,math
from pathlib import Path
from time import perf_counter
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from importlib.metadata import version

def stats(xs):
    x=sorted(xs);return {'n':len(x),'p50_ms':round(statistics.median(x),3),'p95_ms':round(x[math.ceil(.95*len(x))-1],3)}

async def test(checkout,home,fixture):
    home.mkdir();env={**os.environ,'AIPC_HOME':str(home),'HOME':str(home),'USERPROFILE':str(home),'APPDATA':str(home),'LOCALAPPDATA':str(home),'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1','PYTHONPATH':''}
    args=StdioServerParameters(command=sys.executable,args=['-B','-m','aipc','mcp','--profile','full'],cwd=str(checkout),env=env)
    results={};bytes_={}
    with open(os.devnull,'w') as err, __import__('contextlib').nullcontext():
        async with stdio_client(args,errlog=err) as pipes,ClientSession(*pipes) as session:
            await session.initialize()
            names={t.name for t in (await session.list_tools()).tools}
            assert {'fs_read','fs_list','fs_stat','fs_find','aipc_status'}<=names
            for i in range(9):
                for name,params in [('fs_read',{'path':str(fixture/f'f{i}.txt'),'limit':1024}),('fs_list',{'path':str(fixture)}),('fs_stat',{'path':str(fixture/f'f{i}.txt')}),('fs_find',{'path':str(fixture),'pattern':'*.txt','max_results':20})]:
                    t=perf_counter();r=await session.call_tool(name,params);elapsed=(perf_counter()-t)*1000
                    assert not r.isError,(name,r.model_dump())
                    data=r.structuredContent or json.loads(r.content[0].text);assert data.get('ok') is True,(name,data)
                    if i:
                        results.setdefault(name,[]).append(elapsed);bytes_.setdefault(name,[]).append(len(r.model_dump_json(by_alias=True,exclude_none=True).encode()))
    return results,bytes_

async def run(a):
    tests=[(k,Path(v).resolve()) for k,v in (x.split('=',1) for x in a.test)];output={}
    with tempfile.TemporaryDirectory(dir=a.work,prefix='io-pair-') as tmp:
        root=Path(tmp);fixture=root/'fixture';fixture.mkdir()
        for i in range(300):(fixture/f'f{i}.txt').write_text('Synthetic AiPC fixture.\n'*80,encoding='utf-8')
        for n in range(a.repeat):
            for i,(tag,path) in enumerate(tests if n%2==0 else reversed(tests)):
                rows,sizes=await test(path,root/f'home-{n}-{i}',fixture)
                row=output.setdefault(tag,{'times':{},'sizes':{}})
                for k,v in rows.items():row['times'].setdefault(k,[]).extend(v)
                for k,v in sizes.items():row['sizes'].setdefault(k,[]).extend(v)
                print(f'{n+1}/{a.repeat} {tag}',file=sys.stderr,flush=True)
    for row in output.values():
        row['summary']={k:stats(v) for k,v in row.pop('times').items()};row['result_utf8_bytes_median']={k:statistics.median(v) for k,v in row.pop('sizes').items()}
    return {'python':sys.version.split()[0],'sdk':version('mcp'),'fixture':'300 synthetic text files, equal local filesystem; no desktop or network tools','results':output}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--test',action='append',required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--repeat',type=int,default=6);a=p.parse_args();r=asyncio.run(run(a));a.output.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print(json.dumps(r,indent=2))
