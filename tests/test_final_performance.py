"""Differential regression checks for final measured optimizations; local fixtures only."""
import asyncio
import base64
import collections
from copy import deepcopy
import datetime
import functools
import io
import json
from pathlib import Path
import random

import pytest
from aipc import audit, config, developer_v12 as dev, desktop_glass as glass, desktop_v12 as desktop
from aipc import model_registry as models, client_registry as clients, server, panic, vision_v12


def test_clone_config_isolated_shared_cycles_and_other_safe_yaml_types():
    aliased=['token-free-example',{'s':{1,2}}]
    cfg={'a':aliased,'b':aliased,'stamp':datetime.date(2026,1,1)}
    cfg['cycle']=cfg; aliased.append(cfg)
    fast=config._clone_config(cfg); ref=deepcopy(cfg)
    assert fast['a'][:2]==ref['a'][:2] and fast['stamp']==ref['stamp']
    assert fast is fast['cycle'] and fast['a'] is fast['b'] and fast['a'][2] is fast
    fast['a'][1]['s'].clear();fast['a'].append('other')
    assert cfg['a'][1]['s']=={1,2} and len(cfg['a'])==3


def test_config_dir_reacts_to_missing_and_replaced_path(monkeypatch,tmp_path):
    destination=tmp_path/'local'
    monkeypatch.setenv('AIPC_HOME',str(destination));assert config.config_dir()==destination
    destination.rmdir();assert config.config_dir()==destination and destination.is_dir()
    destination.rmdir();destination.write_text('a file')
    with pytest.raises(OSError):config.config_dir()


def test_audit_tail_public_exact_order_and_filter(monkeypatch,tmp_path):
    monkeypatch.setenv('AIPC_HOME',str(tmp_path));rows=[]
    for i in range(13):
        rows.append({'tool':'aipc_status' if i%2 else 'python_syntax','ts':'2026-01-01T00:00:%02d'%i,'mode':'auto','decision':'allow-once','ok':i%3!=0,'args':'secret=NEVER-FORWARD','note':'private'})
    rows.append({'tool':'invalid tool name','ts':'unsafe','mode':'???','decision':'secret','ok':'false','args':'private'})
    path=tmp_path/'audit.log';path.write_text('legacy bad line\n'+'\n'.join(json.dumps(x) for x in rows)+'\n{}\n',encoding='utf-8')
    expected=[audit._public_event(x) for x in rows]
    assert [json.loads(v) for v in audit.tail_log(5)]==expected[-5:]
    assert audit.tail_events(2,'2026-01-01T00:00:05','aipc_status')==[x for x in expected[-6:] if x['tool']=='aipc_status' and x['ts']>='2026-01-01T00:00:05'][-2:]
    assert 'private' not in repr(audit.tail_events(100)) and 'NEVER-FORWARD' not in repr(audit.tail_events(100))


@pytest.mark.parametrize('query',['','qwen','open ai','DeepSeek','none-present-qa','  ','GPT GPT','gpt-6.3'])
@pytest.mark.parametrize('start',[0,5,1700,2000])
def test_model_search_exact_differential(query,start):
    terms=query.casefold().split();matches=[rec for keys,rec in models._snapshot()[2] if not terms or all(t in keys for t in terms)]
    want=[m.public() for m in matches[start:start+8]];total=len(matches)
    assert models.search_models(query,start,8)=={'ok':True,'total':total,'items':want,'next':start+len(want) if start+len(want)<total else None}


@pytest.mark.parametrize('query',['','code','ide python','VS CODE','made-up','  '])
@pytest.mark.parametrize('offset',[0,5,90])
def test_client_search_exact_differential(query,offset):
    terms=clients._norm(query).split();matches=[r for s,r in clients._load()[1] if all(t in s for t in terms)]
    want=[clients._public(r,clients._SHORT) for r in matches[offset:offset+8]]
    assert clients.list_clients(query,limit=8,offset=offset)=={'ok':True,'total':len(matches),'items':want,'next_offset':offset+8 if offset+8<len(matches) else None}


def test_desktop_filter_exact_differential():
    tools=desktop.load_tools()
    for text in ('','window','read file','VISION','nullable','    '):
        for category in ('','Vision','Workspace','absent'):
            words=text.casefold().split()
            expected=[t for t in tools if (not category or t.category==category) and all(w in ' '.join((t.name,t.category,t.description,*t.args)).casefold() for w in words)]
            assert desktop.filter_tools(tools,text,category)==expected


def _legacy_indent(text):
    rows=text.splitlines();hist=collections.Counter(); mixed=[]
    for n,line in enumerate(rows,1):
        if not line.strip():continue
        prefix=line[:len(line)-len(line.lstrip(' \t'))]
        hist[f"spaces:{prefix.count(' ')},tabs:{prefix.count(chr(9))}"]+=1
        if ' ' in prefix and '\t' in prefix:mixed.append(n)
    return {'ok':True,'lines':len(rows),'styles':dict(hist.most_common(dev.MAX_ITEMS)),'mixed_lines':mixed[:dev.MAX_ITEMS]}


def test_indent_exact_differential():
    rng=random.Random(103)
    samples=['', '\n\r\n\t  ', ' \tx\r\ny\t\n\t y\u2028\u00a0zz\n', 'x\n'*40000, ' \tx\n'*5000]
    for _ in range(100):
        samples.append(''.join(rng.choice([' ','\t','\n','\r','x','\u00a0','\u2029','\u3000','y']) for _ in range(3000)))
    for sample in samples:
        got=dev.text_indentation_summary(sample); want=_legacy_indent(sample)
        assert got==want and list(got['styles'])==list(want['styles'])


def test_shell_single_pass_matches_legacy_and_keeps_nonce_escape(monkeypatch):
    nonce='unique-test-nonce';monkeypatch.setattr(glass.secrets,'token_urlsafe',lambda n:nonce)
    root=Path(glass.__file__).with_name('art');view={'text':'@@NONCE@@ </script>&<> @@CSS@@'};ticket='test-ticket'
    boot=json.dumps({'view':view,'ticket':ticket},ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    shell=(root/'studio-shell.html').read_text('utf-8')
    for name in ('home','catalog','diagnostics','activity','settings'):
        shell=shell.replace(f'@@POSTER_{name.upper()}@@','data:image/webp;base64,'+base64.b64encode((root/f'poster-{name}.webp').read_bytes()).decode('ascii'))
    expected=shell.replace('@@CSS@@',(root/'kaplya.css').read_text('utf-8')).replace('@@MATERIAL@@',(root/'studio-material.css').read_text('utf-8')+'\n'+(root/'studio-adapters.css').read_text('utf-8')).replace('@@JS@@',(root/'studio-ui.js').read_text('utf-8').replace('/* @@ADAPTIVE_JS@@ */',(root/'studio-adapters.js').read_text('utf-8'))).replace('@@NONCE@@',nonce).replace('@@DATA@@',boot)
    result=glass.assemble(view,ticket)
    assert result==expected and 'nonce="'+nonce+'"' in result and boot in result


def make_reviewed(n):
    from PIL import Image
    frames=[]
    for index in range(n):
        image=Image.new('RGB',(16,12),(index*50,100,30));buf=io.BytesIO();image.save(buf,'JPEG',quality=76,optimize=False);raw=buf.getvalue()
        frames.append({'t_ms':index*50,'width':16,'height':12,'bytes':len(raw),'image_b64':base64.b64encode(raw).decode('ascii')})
    return {'ok':True,'untrusted':True,'source':'screen','frames':frames,'stats':{'selected_frames':n}}


@pytest.mark.parametrize('n',[0,1,3])
def test_reviewed_image_wire_exact(n):
    from mcp.server.fastmcp.utilities.types import Image
    result=make_reviewed(n); wire=server._reviewed_image_blocks(result)
    assert len(wire)==n+1
    for old,new in zip(result['frames'],wire[:n]):
        legacy=Image(data=base64.b64decode(old['image_b64']),format='jpeg').to_image_content()
        assert new.model_dump_json(by_alias=True)==legacy.model_dump_json(by_alias=True)
    assert wire[-1]['frames']==[{k:v for k,v in x.items() if k!='image_b64'} for x in result['frames']]
    assert 'image_b64' not in json.dumps(wire[-1])


def test_reviewed_image_adapter_real_sdk_dispatch_only_after_success(monkeypatch,tmp_path):
    monkeypatch.setenv('AIPC_HOME',str(tmp_path));monkeypatch.setattr(server,'_prewarm',lambda *_:None);monkeypatch.setattr(panic,'start_watcher',lambda:False)
    state={'data':make_reviewed(3)}
    @functools.wraps(vision_v12.observe_foreground)
    def fake(*args,**kwargs):return deepcopy(state['data'])
    monkeypatch.setattr(vision_v12,'observe_foreground',fake);server._reset_limits();server._reset_taint()
    mcp=server.create_server('vision')
    out=asyncio.run(mcp.call_tool('observe_foreground',{}));assert len(out)==4 and all(block.type=='image' for block in out[:3]);assert 'image_b64' not in out[-1].text
    state['data']={'ok':False,'reason':'cancelled'}
    err=asyncio.run(mcp.call_tool('observe_foreground',{}));assert err.isError and err.structuredContent['reason']=='cancelled';assert not any(x.type=='image' for x in err.content)

@pytest.mark.parametrize('profile', ['minimal','browser'])
def test_legacy_start_skips_disabled_extensions_and_prompt_guard_still_knows_them(monkeypatch,profile):
    from aipc import prompt_profiles
    calls=[];original=server._extension_registry
    def tracked():calls.append(1);return original()
    monkeypatch.setattr(server,'_extension_registry',tracked)
    monkeypatch.setattr(server,'_prewarm',lambda *_:None);monkeypatch.setattr(panic,'start_watcher',lambda:False)
    mcp=server.create_server(profile);assert calls==[]
    names={x.name for x in mcp._tool_manager.list_tools()};assert names==server.PROFILES[profile]
    # Even a hypothetical faulty advisory compiler must not mention a hidden
    # extension name. It gets rejected by the same full-name check on demand.
    monkeypatch.setattr(prompt_profiles,'compile_prompt',lambda *a,**kw:{'text':'Consider python_syntax for this unavailable operation.'})
    result=asyncio.run(mcp.get_prompt('aipc_session',{'model':'auto','client':'auto'}));text=result.messages[0].content.text
    assert text==server._bound_prompt(names) and 'python_syntax' not in text and calls==[1]
    result=asyncio.run(mcp.get_prompt('aipc_session',{'model':'auto','client':'auto'}));assert calls==[1]


def test_review_gate_preserved_for_nonread_only(monkeypatch,tmp_path):
    monkeypatch.setenv('AIPC_HOME',str(tmp_path));server._reset_limits();server._reset_taint()
    cfg=config.load_config();cfg['mode']='auto';config.save_config(cfg)
    monkeypatch.setattr(server,'_active_window_title',lambda:'Safe test window')
    monkeypatch.setattr(vision_v12,'review_in_progress',lambda:True)
    assert server._wrap('aipc_status',lambda:{'ok':True})['ok']
    result=server._wrap('mouse_click',lambda *a:pytest.fail('review must block input'),1,1)
    assert result['reason']=='denied' and 'capture review' in result['error'].lower()
