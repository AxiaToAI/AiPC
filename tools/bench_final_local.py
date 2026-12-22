"""Paired unprofiled measurements of local read-only algorithms, no real desktop capture/network.
Run on the same Python environment with --test BEFORE=checkout --test AFTER=checkout.
All writable fixtures live in --work; processes alternate order across rounds.
"""
from __future__ import annotations
import argparse, base64, hashlib, io, json, math, os, random, statistics, subprocess, sys, tempfile
from pathlib import Path
from time import perf_counter_ns


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()


def worker(checkout,home):
    sys.path.insert(0,str(checkout));home.mkdir(parents=True,exist_ok=True)
    os.environ['AIPC_HOME']=str(home)
    timings={}; proofs={}
    t=perf_counter_ns();from aipc import desktop_v12 as desktop
    timings['desktop_module_import']=[(perf_counter_ns()-t)/1e6]
    proofs['desktop_import_asyncio']=('asyncio' in sys.modules)
    from aipc import config, audit, server, developer_v12 as dev, policy, desktop_glass as glass, model_registry as models, client_registry as clients
    from PIL import Image
    from mcp.server.fastmcp.utilities.types import Image as SDKImage
    cfg=config.load_config();cfg['safety']['max_calls_per_min']=10000;config.save_config(cfg)
    policy.register_trusted_tools({'python_syntax':'read'});server._reset_limits();server._reset_taint()
    log=home/'audit.log';records=[{'tool':'python_syntax' if i%2 else 'aipc_status','ts':'2026-01-01T00:00:%02d'%(i%60),'decision':'auto-allow','mode':'ask','ok':True,'args':'fixture-only-private'} for i in range(240)]
    log.write_text('\n'.join(json.dumps(x) for x in records)+'\n',encoding='utf-8')
    def run(name,fn,n):
        fn(-1);clock=perf_counter_ns;values=[];value=None
        for i in range(n):
            t=clock();value=fn(i);values.append((clock()-t)/1e6)
        timings[name]=values;proofs[name]=digest(value)
    run('config_hot',lambda i:config.load_config(),300)
    run('audit_tail_80_of_240',lambda i:audit.tail_events(80),120)
    run('guarded_python_syntax',lambda i:server._wrap('python_syntax',dev.python_syntax,f'x={i+1000}'),100)
    # Warm model index explicitly; query content is not cached.
    total=models.search_models('')['total'];assert total>=1719
    proofs['model_count']=total
    run('models_empty_page',lambda i:models.search_models('',0,8),400)
    run('models_one_term',lambda i:models.search_models('qwen',0,8),400)
    run('models_two_terms',lambda i:models.search_models('open ai',0,8),400)
    run('clients_one_term',lambda i:clients.list_clients('code',limit=8,offset=0),400)
    fixed_tools=desktop.load_tools();run('desktop_filter_two_terms',lambda i:[x.name for x in desktop.filter_tools(fixed_tools,'read file')],250)
    text='x\n'*20000+' \ty\n'*10000
    run('indent_80000chars',lambda i:dev.text_indentation_summary(text),35)
    view=glass.Bridge(cfg)._view();glass.secrets.token_urlsafe=lambda n:'local-benchmark-nonce'
    run('assemble_html_en',lambda i:len(glass.assemble(view,'local-benchmark-ticket').encode()),30)
    rng=random.Random(632);img=Image.frombytes('RGB',(480,480),rng.randbytes(480*480*3));buf=io.BytesIO();img.save(buf,'JPEG',quality=76,optimize=False);pix=buf.getvalue()
    frame={'t_ms':0,'width':480,'height':480,'bytes':len(pix),'image_b64':base64.b64encode(pix).decode('ascii')};response={'ok':True,'untrusted':True,'source':'screen','frames':[dict(frame,t_ms=t) for t in (0,50,100)],'stats':{'selected_frames':3}}
    proofs['synthetic_jpeg_each_bytes']=len(pix)
    def image_adapter(i):
        if hasattr(server,'_reviewed_image_blocks'):
            blocks=server._reviewed_image_blocks(response)
        else:
            frames=response['frames'];meta={k:v for k,v in response.items() if k!='frames'};meta['frames']=[{k:v for k,v in f.items() if k!='image_b64'} for f in frames]
            blocks=[SDKImage(data=base64.b64decode(f['image_b64']),format='jpeg').to_image_content() for f in frames]+[meta]
        # Return SDK objects; hashing/serialization outside timing for match.
        return blocks
    run('reviewed_image_3',image_adapter,180)
    # Exact canonical comparison of SDK image payloads and metadata.
    proofs['reviewed_image_3']=digest([x.model_dump(by_alias=True) if hasattr(x,'model_dump') else x for x in image_adapter(-1)])
    print(json.dumps({'times':timings,'proofs':proofs}))


def stats(values):
    arr=sorted(values);return {'n':len(arr),'p50_ms':round(statistics.median(arr),6),'p95_ms':round(arr[math.ceil(.95*len(arr))-1],6)}


def main(args):
    tests=[(k,Path(v).resolve()) for k,v in (x.split('=',1) for x in args.test)]
    output={};args.work.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=args.work,prefix='local-pair-') as tmp:
        for n in range(args.repeat):
            order=tests if n%2==0 else tests[::-1]
            for i,(tag,checkout) in enumerate(order):
                env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1','PYTHONNOUSERSITE':'1','PYTHONPATH':''}
                p=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(checkout),str(Path(tmp)/f'{n}-{i}')],cwd=str(checkout),env=env,capture_output=True,encoding='utf-8',timeout=90,check=True)
                data=json.loads(p.stdout);row=output.setdefault(tag,{'times':{},'proofs':data['proofs']});assert row['proofs']==data['proofs']
                for key,vals in data['times'].items():row['times'].setdefault(key,[]).extend(vals)
                print(f'{n+1}/{args.repeat}: {tag}',file=sys.stderr,flush=True)
    for row in output.values():row['summary']={k:stats(v) for k,v in row.pop('times').items()}
    report={'python':sys.version.split()[0],'description':'Unprofiled paired local fixtures; p95 across per-call timings; GUI import excludes Python process startup and WebView2; JPEG is synthetic and already reviewed, no live capture.','results':output}
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,indent=2))


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--test',action='append',required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--repeat',type=int,default=5);main(p.parse_args())
