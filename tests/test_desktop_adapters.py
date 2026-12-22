"""Read-only adaptive GUI contracts. Every metadata HTTP dependency is stubbed."""
from types import SimpleNamespace
import json
import sys

import pytest

from aipc import desktop_adapters as ad, desktop_glass as gui, desktop_adapter_strings as txt


def catalogs(monkeypatch):
    from aipc import model_registry as mr, client_registry as cr, prompt_profiles as pp
    monkeypatch.setattr(mr,"search_models",lambda q,start,limit:{"items":[{"id":"demo/research","title":"Research","provider":"Sample","status":"documented"}],"total":17})
    monkeypatch.setattr(cr,"list_clients",lambda q,limit,offset:{"items":[{"id":"demo","name":"Demo editor","status":"documented"}],"total":1})
    monkeypatch.setattr(mr,"lookup_model",lambda x:{"id":x,"title":"Test","status":"unknown","capabilities":{"vision":None,"native_tools":False,"context":1024}})
    monkeypatch.setattr(cr,"client_info",lambda x:{"ok":x=="demo","id":"demo" if x=="demo" else "","name":"Demo editor","status":"documented"})
    monkeypatch.setattr(cr,"preview_client_config",lambda client, profile:{"ok":False,"reason":"no_template"})
    monkeypatch.setattr(pp,"compile_prompt",lambda *a,**kw:{"text":"Read-only example.","profile":kw["profile"]})


def test_lite_boot_localizes_without_a_registry_request(monkeypatch):
    from aipc import model_updates as up
    monkeypatch.setattr(up,"request_refresh",lambda **kw:pytest.fail("unexpected network operation"))
    b=gui.Bridge({"language":"ru","ui":{"adaptive_model":"example/v2"}})
    view=b._view();assert view["adaptive"]["labels"]["models"]=="Модели"
    assert view["adaptive"]["model"]=="example/v2" and view["adaptive"]["client"]=="auto"
    assert len(txt.labels("ru"))==len(txt.labels("zz-ZZ")) and txt.labels("zz-ZZ")==txt.labels("en")
    html=gui.assemble(view,b._ticket)
    assert 'function renderAdapters(' in html and '/* @@ADAPTIVE_JS@@ */' not in html
    assert "connect-src 'none'" in html and len(html.encode("utf-16le"))<1536*1024


def test_paging_and_capabilities_never_imply_unknown_support(monkeypatch):
    catalogs(monkeypatch)
    assert ad.rows("models","demo","8")["next"]==16
    assert ad.rows("clients")["next"] is None
    d=ad.details("new/test","demo","full")
    assert d["caps"]=={"vision":None,"native_tools":False,"structured_output":None}
    assert d["profile"]=="workspace"  and d["activeProfile"]=="full" and d["config"]==""
    assert d["prompt"]=="Read-only example."
    # Draft selection does not mutate any other client or the shared previous cfg.
    old={"ui":{"desktop_profile":"minimal"},"keep":123}
    assert ad.merged_config(old,"new/test","auto")["ui"]["adaptive_model"]=="new/test"
    assert old=={"ui":{"desktop_profile":"minimal"},"keep":123}
    with pytest.raises(ValueError): ad.merged_config(old,"new/test","not-real")
    for kind,q,offset in (("bad","","0"),("models","b"*97,"0"),("models","\n","0"),("clients","","-1")):
        with pytest.raises(ValueError):ad.rows(kind,q,offset)


def test_update_explicit_single_action_and_cooldown_without_network(monkeypatch):
    from aipc import model_updates as up
    events=[];state={"enabled":False,"running":False,"due":True,"last_checked":None}
    monkeypatch.setattr(up,"status",lambda:state)
    monkeypatch.setattr(up,"set_enabled",lambda on:state.__setitem__("enabled",on))
    monkeypatch.setattr(up,"request_refresh",lambda *,manual:events.append(manual))
    assert ad.updates()["enabled"] is False
    ad.on_start();assert events==[]
    ad.updates("check");assert events==[True] and not state["enabled"]
    assert ad.updates("enable")["enabled"] and events==[True,False]
    ad.updates("disable");ad.on_start();assert events==[True,False]
    with pytest.raises(ValueError):ad.updates("https://example.test/")


def test_new_messages_keep_origin_ticket_arg_length_and_rate_independent(monkeypatch):
    b=gui.Bridge({})
    monkeypatch.setattr(ad,"rows",lambda a,b,c:{"items":[]})
    def send(method,args,source="about:blank",ticket=None):
        return gui.dispatch_message(b,json.dumps(dict(type="aipc-v1",id=7,method=method,args=args,ticket=ticket if ticket is not None else b._ticket)),source)
    assert send("adapter_search",["models","x","0"])["error"]=="PermissionError"
    b._guarded=True
    assert send("adapter_search",["models","x"*40,"0"])["result"]=={"items":[]}
    assert send("adapter_search",["models","x"*97,"0"]) is None
    assert send("adapter_search",["models","","0"],"https://example.test") is None
    assert send("adapter_updates",["settings"],ticket="untrusted")["error"]=="PermissionError"
    assert send("save_preferences",["x"*33,"minimal","dark"]) is None
    for v in ("../../model;run","file\nname","a"*129,""):
        with pytest.raises(ValueError):ad.safe_id(v)

