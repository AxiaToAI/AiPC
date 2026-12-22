"""Local catalog adapter for the desktop, independent of the worker and its tools."""
from __future__ import annotations

import re

from .desktop_adapter_strings import labels

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+~-]{0,127}\Z", re.ASCII)
PAGE_SIZE = 8
_TYPES = ("models", "clients")


def safe_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("Invalid catalog ID")
    return value


def _text(v, length=160):
    return "".join(x for x in str(v or "") if x.isprintable())[:length]


def _ready_snippet(value):
    if not isinstance(value, str) or len(value) > 16000:
        return ""
    return "".join(c for c in value if c in "\r\n\t" or c.isprintable())


def prefs(cfg):
    ui = cfg.get("ui", {})
    if not isinstance(ui, dict):
        ui = {}
    return tuple(v if isinstance(v,str) and _ID.fullmatch(v) else "auto"
                 for v in (ui.get("adaptive_model"), ui.get("adaptive_client")))


def bootstrap(cfg, lang):
    model, client = prefs(cfg)
    # No enumeration, status check or network on cold launch.
    return {"model": model, "client": client, "labels": labels(lang)}


def rows(kind, query="", offset="0"):
    from . import client_registry, model_registry
    if kind not in _TYPES or not isinstance(query,str) or len(query)>96 or not all(c.isprintable() for c in query):
        raise ValueError("Invalid catalog search")
    if not isinstance(offset,str) or not re.fullmatch(r"[0-9]{1,6}",offset):
        raise ValueError("Invalid catalog page")
    start = int(offset)
    if kind=="models":
        raw=model_registry.search_models(query,start=start,limit=PAGE_SIZE)
    else:
        raw=client_registry.list_clients(query,limit=PAGE_SIZE,offset=start)
    xs=[]
    for r in raw.get("items",[])[:PAGE_SIZE]:
        ident=r.get("id","")
        if not isinstance(ident,str) or not _ID.fullmatch(ident):
            continue
        xs.append({"id":ident, "name":_text(r.get("title") or r.get("name") or ident),
                   "status":_text(r.get("status"),32), "group":_text(r.get("provider") or r.get("kind"),60)})
    total=max(0,int(raw.get("total",0)))
    return {"items":xs,"offset":start,"total":total,"next":start+PAGE_SIZE if start+PAGE_SIZE<total else None}


def details(model, client, profile):
    from . import client_registry, model_registry, prompt_profiles
    safe_id(model);safe_id(client)
    mr=model_registry.lookup_model(model)
    if client=="auto":cr={}
    else:cr=client_registry.client_info(client)
    if client!="auto" and (not cr.get("ok",True) or not cr.get("id")):
        raise ValueError("Unknown client")
    caps=mr.get("capabilities") or {}
    # Generate a read-only project example. It does not silently select the
    # broadly privileged profile or provision a process in a third-party host.
    export_profile=profile if profile in ("workspace","developer") else "workspace"
    cmd=prompt_profiles.compile_prompt(model,host=client if client!="auto" else "generic",profile=export_profile)
    conf=(client_registry.preview_client_config(client,profile=export_profile) if cr else {})
    status=str(mr.get("status") or "unknown")
    context=caps.get("context")
    return {"model": model, "client": client,
            "modelName":_text((mr.get("title") if mr.get("status")!="unknown" else model) or model),"clientName":_text(cr.get("name") or client),
            "modelStatus":status if status in ("documented","discovered","unknown") else "unknown",
            "clientStatus":_text(cr.get("status") or "unknown",32),
            "caps":{k:caps[k] if type(caps.get(k)) is bool else None for k in ("native_tools","vision","structured_output")},
            "context":context if type(context) is int and context>0 else None,
            "profile":export_profile, "activeProfile":profile, "prompt":_ready_snippet(cmd.get("text")),
            "config":_ready_snippet(conf.get("text")) if conf.get("ok") else "",
            "format":_text(conf.get("format") or "",32),"source":_text(mr.get("source") or mr.get("source_url"),250),
            "clientSource":_text(cr.get("docs_url"),250)}


def merged_config(cfg, model, client):
    safe_id(model);safe_id(client)
    if client!="auto":
        from .client_registry import client_info
        result=client_info(client)
        if not result.get("ok",True) or not result.get("id"):
            raise ValueError("Unknown client")
    out=dict(cfg)
    ui=dict(out["ui"]) if isinstance(out.get("ui"),dict) else {}
    ui.update(adaptive_model=model, adaptive_client=client)
    out["ui"]=ui
    return out


def _updates_view(s):
    stamp=s.get("last_checked")
    return {"enabled":s.get("enabled") is True,"running":s.get("running") is True,
            "last_checked":stamp if isinstance(stamp,(int,float)) and not isinstance(stamp,bool) and 0<stamp<100000000000 else None,
            "last_result":_text(s.get("last_result"),24), "count":max(0,min(int(s.get("count") or 0),100000)),
            "stale":s.get("stale") is True,"source":"OpenRouter",
            **{k:s[k] if type(s.get(k)) is int and s[k]>=0 else None for k in ("added_since_previous","removed_since_previous")}}


def updates(action="status"):
    from . import model_updates
    if action=="status":return _updates_view(model_updates.status())
    if action=="check":
        model_updates.request_refresh(manual=True)
    elif action in ("enable","disable"):
        model_updates.set_enabled(action=="enable")
        if action=="enable":model_updates.request_refresh(manual=False)
    else:raise ValueError("Unknown update action")
    return _updates_view(model_updates.status())


def on_start():
    from . import model_updates
    state=model_updates.status()
    if state.get("enabled") and state.get("due"):model_updates.request_refresh(manual=False)

