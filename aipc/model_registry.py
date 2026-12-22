"""Offline advisory model registry. No authenticated API, network or device inspection.

Model IDs are selectors, never instructions. Discovery cannot provide capabilities
or aliases. Only explicitly documented, local records can select capability rules.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from functools import lru_cache

from .model_catalog_data import DISCOVERY_IDS, SNAPSHOT_DATE

ROUTER = "https://openrouter.ai/api/v1/models"
ARENA = "https://arena.ai/leaderboard/chat/text"
TRACKER = "https://aireleasetracker.com/"
CHECKED = "2026-12-21"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,62}/[A-Za-z0-9][A-Za-z0-9_.:+-]{0,109}\Z", re.ASCII)

# Only manually linked, observed labels. These are provenance, not host routing,
# benchmarks, permissions, availability or evidence of any technical feature.
CROSSCHECKS = {
    "openai/gpt-6.3-astra": (ARENA, TRACKER),
    "google/gemini-3.8-flash": (ARENA,),
    "anthropic/claude-opus-5-5": (ARENA,),
    "anthropic/claude-fable-5-2": (ARENA,),
    "mistralai/mistral-5-flash": (TRACKER,),
    "mistralai/mistral-5-nano": (TRACKER,),
    "google/gemini-4-carbon": (ARENA,),
    "google/gemini-helium": (ARENA, TRACKER),
    "meta/muse-glimmer-1.5": (TRACKER,),
}

@dataclass(frozen=True)
class _Record:
    id: str
    title: str
    provider: str
    family: str
    status: str
    source: str
    checked_on: str | None
    caps: tuple = (None, None, None, None)
    aliases: tuple = ()

    def public(self):
        return {"id": self.id, "title": self.title, "provider": self.provider,
                "family": self.family, "status": self.status, "source": self.source,
                "sources": [self.source, *CROSSCHECKS.get(self.id.lower(), ())] if self.source else [],
                "checked_on": self.checked_on, "tested": False,
                "capabilities": dict(zip(("native_tools","vision","structured_output","context"), self.caps))}

_UNKNOWN = _Record("auto", "Automatic / unknown", "", "", "unknown", "", None)

def _authored():
    def model(id, title, provider, family, source, caps, aliases=()):
        return _Record(id, title, provider, family, "documented", source, CHECKED,
                       tuple(caps), tuple(aliases))
    oa="https://developers.openai.com/api/docs/models/"
    claude="https://platform.claude.com/docs/en/models/overview"
    hf="https://huggingface.co/"
    gemma="https://gemma.ai/models/gemma-3/"
    mistral="https://docs.mistral.ai/resources/release-notes/2026-12-17-mistral-5-nano-and-flash-public-preview"
    for id,title,n in (("gpt-6.3-astra","GPT-6.3 Astra",1050000),("gpt-6.2-astra","GPT-6.2 Astra",1050000),
                       ("gpt-5.5","GPT-5.5",1050000),("gpt-5.4","GPT-5.4",1050000),
                       ("gpt-5.4-mini","GPT-5.4 mini",400000),("gpt-5.4-nano","GPT-5.4 nano",400000),
                       ("gpt-4.1","GPT-4.1",1047576)):
        aliases=(id, title.replace("GPT-","GPT "))
        if id=="gpt-4.1": aliases+=("gpt-4.1-2025-04-14","openai/gpt-4.1-2025-04-14")
        yield model("openai/"+id,title,"OpenAI","gpt",oa+id,(True,True,True,n),aliases)
    for id,title,router in (("claude-opus-5-5","Claude Opus 5.5","claude-opus-5.5"),
                            ("claude-sonnet-5-5","Claude Sonnet 5.5","claude-sonnet-5.5"),
                            ("claude-haiku-5-5","Claude Haiku 5.5","claude-haiku-5.5"),
                            ("claude-fable-5-2","Claude Fable 5.2","claude-fable-5.2")):
        yield model("anthropic/"+id,title,"Anthropic","claude",claude,
                    (True,True,None,1000000),(id, "anthropic/"+router))
    yield model("google/gemini-3.8-flash","Gemini 3.8 Flash","Google","gemini",
                "https://aistudio.google.com/docs/models/gemini-3.8-flash",(True,True,True,1048576),("gemini-3.8-flash",))
    for variant in ("flash","nano"):
        id="mistral-5-"+variant
        yield model("mistralai/"+id,"Mistral 5 "+variant.title(),"Mistral AI","mistral",mistral,
                    (True,True,True,1000000),(id,"mistral-5-0-"+variant,"mistralai/mistral-5-0-"+variant))
    yield model("mistralai/mistral-small-2506","Mistral Small 3.2","Mistral AI","mistral",
                "https://docs.mistral.ai/resources/release-notes/2025-06-23-mistral-small-3-2-api-available",
                (True,True,True,128000),("mistral-small-2506",))
    id="Qwen/Qwen3-4B-Instruct-2507"
    yield model(id,"Qwen3 4B Instruct 2507","Qwen","qwen",hf+id,
                (True,None,None,262144),("qwen3-4b-instruct-2507",))
    id="Qwen/Qwen2.5-VL-7B-Instruct"
    yield model(id,"Qwen2.5 VL 7B Instruct","Qwen","qwen",hf+id,
                (None,True,None,None),("qwen2.5-vl-7b-instruct",))
    id="microsoft/Phi-4-mini-instruct"
    yield model(id,"Phi-4 mini instruct","Microsoft","phi",hf+id,
                (True,None,None,128000),("phi-4-mini-instruct",))
    id="Nanbeige/Nanbeige4.3-3B"
    yield model(id,"Nanbeige 4.3 3B","Nanbeige","nanbeige",hf+id,
                (True,None,None,None),("Nanbeige4.3-3B",))
    # Finite, documented Gemma 3 IT sizes. Visual input is established for
    # 4B/12B/27B; keep 1B vision unspecified rather than extrapolating.
    for size,vision,ctx in (("1b",None,32768),("4b",True,131072),("12b",True,131072),("27b",True,131072)):
        tail="gemma-3-"+size+"-it"
        yield model("google/"+tail,"Gemma 3 "+size.upper()+" IT","Google","gemma",gemma,
                    (None,vision,None,ctx),(tail,))

    # Lists below are exact reviewed cards, not patterns accepted at lookup.
    # An unlisted suffix, routed alias, derivative, or sibling stays untrusted.
    def card(id, org, family, caps):
        title=id.split("/")[1]
        return model(id,title,org,family,hf+id,caps,(title,))
    for tail in ("Qwen3.5-0.8B","Qwen3.5-2B","Qwen3.5-4B","Qwen3.5-9B","Qwen3.5-27B",
                 "Qwen3.5-35B-A3B","Qwen3.5-122B-A10B"):
        # Each linked post-trained card documents image processing and the
        # qwen3_coder parser; native window, not extrapolated context.
        yield card("Qwen/"+tail,"Qwen","qwen",(True,True,None,262144))
    # Qwen4 model card: native 1,048,576 + images. It names cloud-side built-in
    # tools but this alone is not proof of an arbitrary host's function parser.
    yield card("Qwen/Qwen4-35B-A3B","Qwen","qwen",(None,True,None,1048576))
    for tail in ("Qwen3-Coder-30B-A3B-Instruct","Qwen3-Coder-480B-A35B-Instruct"):
        yield card("Qwen/"+tail,"Qwen","qwen-coder",(True,None,None,262144))
    for tail,vision in (("Kimi-K2.5",True),("Kimi-K2.6",True),("Kimi-K2-Thinking",None)):
        yield card("moonshotai/"+tail,"Moonshot AI","kimi",(True,vision,None,262144))
    for tail in ("MiniMax-M2.5","MiniMax-M2.7"):
        # Both published tool guides; no visual channel claimed.
        yield card("MiniMaxAI/"+tail,"MiniMax","minimax",(True,None,None,None))
    mini="https://platform.minimax.io/docs/api-reference/text-openai-api"
    for tail,tools in (("MiniMax-M3",None),("MiniMax-M3.1-Flash",True),("MiniMax-M4",True)):
        yield model("minimax/"+tail.lower(),tail,"MiniMax","minimax",mini,
                    (tools,True,None,1000000),(tail,))
    ds="https://api-docs.deepseek.com/quick_start/pricing/"
    # Native JSON mode != constrained schema, so the latter stays None.
    yield model("deepseek/deepseek-v4.1-flash-1214","DeepSeek V4.1 Flash 1214","DeepSeek","deepseek",ds,
                (True,True,None,1000000),("deepseek-flash","deepseek-v4.1-flash-1214"))
    yield model("deepseek/deepseek-v4-pro-0813","DeepSeek V4 Pro 0813","DeepSeek","deepseek",ds,
                (True,False,None,1000000),("deepseek-v4-pro","deepseek/deepseek-v4-pro"))
    for tail,vision,n,doc in (
        ("glm-4.7",False,200000,"llm/glm-4.7"),("glm-4.7-flash",False,200000,"llm/glm-4.7"),
        ("glm-5.1",False,200000,"llm/glm-5.1"),("glm-5.3",False,1000000,"llm/glm-5.3"),
        ("glm-5.3-flash",True,1000000,"vlm/glm-5.3-flash"),("glm-5.3-flashx",True,1000000,"vlm/glm-5.3-flash"),
        ("glm-5.4",True,1000000,"llm/glm-5.4")):
        yield model("z-ai/"+tail,tail.upper(),"Z.ai","glm","https://docs.z.ai/guides/"+doc,
                    (True,vision,None,n),(tail,))
    yield card("microsoft/Phi-4-multimodal-instruct","Microsoft","phi",(None,True,None,131072))
    for tail in ("granite-3.3-2b-instruct","granite-3.3-8b-instruct"):
        yield card("ibm-granite/"+tail,"IBM Granite","granite",(True,None,None,None))
    yield model("cohere/command-a-03-2025","Command A 03-2025","Cohere","cohere",
                "https://docs.cohere.com/v2/docs/command-a",(True,None,None,None),("command-a-03-2025",))
    # This is the card's *configured* HF window; its longer optional setting is
    # not asserted as a usable window across deployments.
    yield card("CohereLabs/command-a-vision-07-2025","Cohere","cohere",(None,True,None,32768))

def _norm(value):
    # No Unicode compatibility folding/lookalike aliases, suffix guessing,
    # family-name matching, path resolution or raw name interpolation.
    if type(value) is not str or len(value)>180 or not value.isascii():return ""
    if any(ord(c)<32 or ord(c)==127 for c in value):return ""
    value=" ".join(value.lower().split())
    return value if re.fullmatch(r"[a-z0-9][a-z0-9._+:/ -]{0,177}",value) and ".." not in value else ""

def _valid(value):
    if type(value) is not str or not _ID.fullmatch(value) or ".." in value:return False
    if ":" in value or value.lower().startswith("openrouter/"):return False
    return True

def _index(records):
    canonical = {}
    aliases = {}
    for rec in records:
        key=_norm(rec.id)
        if not key: continue
        if key in canonical: continue
        canonical[key]=rec
    for key,rec in canonical.items():
        # Only local authored records can bind other identifiers. A title in a
        # fetched metadata row can never redirect lookup to another model.
        if rec.status != "documented":continue
        for label in (rec.title, *rec.aliases):
            name=_norm(label)
            if name and name not in canonical:
                if name in aliases and aliases[name] != key: aliases[name]=None
                else: aliases[name]=key
    return canonical,aliases

@lru_cache(maxsize=1)
def _base():
    authored=list(_authored()); canonical,aliases=_index(authored)
    found=[]
    for mid,tag in DISCOVERY_IDS:
        key=_norm(mid)
        if not _valid(mid) or key in canonical or key in aliases: continue
        publisher,title=mid.split("/",1)
        if tag=="hf":url="https://huggingface.co/"+mid
        elif tag=="router":url=ROUTER
        else:continue
        found.append(_Record(mid,title,publisher,"","discovered",url,SNAPSHOT_DATE))
    return _index(authored+found)

def _make_state(extra):
    base,aliases=_base()
    table=dict(base);table.update(extra)
    indices=sorted(table.values(),key=lambda m:(m.status!="documented",m.provider.casefold(),m.title.casefold(),m.id.casefold()))
    # Precompute bounded searchable strings once, not for each GUI key press.
    search=tuple((" ".join((m.id,m.title,m.provider,m.family,*m.aliases)).casefold(),m) for m in indices)
    return table,aliases,search

_lock=threading.RLock()
_state=None

def _overlay(rows):
    if not isinstance(rows,(list,tuple)):return {}
    base,aliases=_base();extra={}
    for row in rows[:3000]:
        if not isinstance(row,dict):continue
        id=row.get("id");source=row.get("source")
        if not _valid(id) or type(source) is not str or source not in {ROUTER,ARENA,"https://arena.ai/leaderboard",TRACKER}:continue
        key=_norm(id)
        if key in base or key in aliases or key in extra:continue
        publisher,tail=id.split("/",1)
        # Rebuild safe display strings from validated identifier only. Ignore all
        # network-supplied descriptions, instructions, links, capabilities, aliases.
        extra[key]=_Record(id,tail,publisher,"","discovered",source,None)
    return extra

def install_discovery(rows):
    """Replace optional, unverified local-cache overlay. Return added IDs. No network."""
    global _state
    extra=_overlay(rows);replacement=_make_state(extra)
    with _lock:_state=replacement
    return len(extra)

def _snapshot():
    global _state
    with _lock:
        if _state is None:
            rows=()
            try:
                from .model_updates import cached_rows
                rows=cached_rows()  # local file only; updater owns network
            except (ImportError,OSError,ValueError,TypeError):
                pass
            _state=_make_state(_overlay(rows))
        return _state

def lookup_model(model_id: str = "auto") -> dict:
    key=_norm(model_id)
    if not key or key in {"auto","unknown","generic"}:return _UNKNOWN.public()
    table,aliases,_=_snapshot()
    rec=table.get(key) or table.get(aliases.get(key))
    return (rec or _UNKNOWN).public()

def search_models(query: str = "", start: int = 0, limit: int = 30) -> dict:
    """Case-insensitive token search across exact IDs, aliases and provider; bounded page."""
    if type(query) is not str or len(query)>160 or type(start) is not int or type(limit) is not int or not (0<=start<=100000 and 1<=limit<=100):
        return {"ok":False,"reason":"invalid_page","total":0,"items":[],"next":None}
    terms=query.casefold().split();index=_snapshot()[2]
    # Fast paths for empty browse and common one-token searches. Sequential
    # filters preserve the same ordering and AND semantics without constructing
    # an ``all`` generator for every record; no user-query or result cache.
    matches = index
    for term in terms:
        matches = [row for row in matches if term in row[0]]
        if not matches:
            break
    total = len(matches)
    items = [rec.public() for _, rec in matches[start:start+limit]]
    return {"ok":True,"total":total,"items":items,"next":start+len(items) if start+len(items)<total else None}