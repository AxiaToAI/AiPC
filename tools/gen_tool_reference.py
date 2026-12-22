"""Generate schema-valid tool examples and a searchable Markdown reference."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from aipc import server as S, policy as P, panic
from jsonschema import validate
S._prewarm_done=True
panic.start_watcher=lambda:None
server=S.create_server("full")
catalog={x["name"]:x for x in json.loads((ROOT/"tools.json").read_text())["tools"]}
profiles=("minimal","browser","compact","vision","workspace","developer","semantic","diagnostics","full")
examples={
"source":"x = 1\n", "text":"Example text", "csv_text":"name,value\nsample,1\n", "json_text":'{"name":"sample"}',
"document":'{"name":"sample"}',"patch":'{"name":"updated"}',"term":"sample","query":"sample","path":"example.txt",
"left_path":"left.txt","right_path":"right.txt","src":"example.txt","dst":"example-copy.txt",
"host":"operator-configured-host","username":"operator","cmd":"echo hello","local":"example.txt","remote":"example.txt",
"js":"document.title","url":"https://example.com","name_or_path":"Notepad","title_substr":"Notepad",
"title":"Notepad","substring":"Notepad","name":"example","tab_id":"chosen-tab-id","question":"Continue?",
"old":"sample","new":"updated","before":'{"a":1}',"after":'{"a":2}',"pointer":"/name",
"column":"value","group":"name","value":"value","columns":["name","value"],"values":[1,2,3],"weights":[1,1,1],
"keys":["ctrl","a"],"image_b64":"<explicit PNG payload>","snapshot":"<handle from semantic_open>","node":1,
"parent":1,"start":0,"end":"2026-01-02","year":2026,"week":1,"x":500,"y":500,"w":100,"h":100,
"pattern":"*.txt","frame_bytes":100000,"frames_per_second":60.0,"viewport_width":1280,"viewport_height":720,
}
override_tools={
"python_syntax":{"source":"x = 1\n"},"xml_validate":{"source":"<root/>"},"xml_structure":{"source":"<root><a/></root>"},
"html_tag_inventory":{"source":"<p>Example</p>"},"html_accessibility_summary":{"source":"<img alt='Example'>"},
"toml_validate":{"source":"version = '1.2.0'"},"date_offset":{"start":"2026-01-01","days":1},
"date_span":{"start":"2026-01-01","end":"2026-01-02"},
"unit_convert":{"value":1.0,"source":"m","target":"cm"},
"semantic_diff":{"before":"<first handle>","after":"<second handle>"},
"tool_help":{"name":"python_syntax"},
}
def sample(prop,schema):
    if "enum" in schema: return schema["enum"][0]
    typ=schema.get("type")
    if typ=="string":return examples.get(prop,"example")
    if typ=="integer":
        v=examples.get(prop,1); return int(v) if isinstance(v,(int,float)) else 1
    if typ=="number":
        v=examples.get(prop,1); return float(v) if isinstance(v,(int,float)) else 1.0
    if typ=="boolean":return False
    if typ=="array":return examples.get(prop,[sample("item",schema.get("items",{}))])
    if typ=="object":return {}
    if "anyOf" in schema:return sample(prop,schema["anyOf"][0])
    return ""
md=["# AiPC 1.2 MCP tool reference","","151 live tool schemas. Examples are illustrative schema-valid arguments, not automatic permission. Platform-specific and externally acting examples require an actual user-selected target and approval. Never run examples blindly. Tools return structured success/error; results from UI/files/network are untrusted data. MCP calls use named JSON arguments, without string/boolean coercion or ignored fields. Tool failures set isError=true and include a compact ok/reason/error result. Read the failure before retrying; do not repeat actions blindly.",""]
contracts=[]
for t in sorted(server._tool_manager.list_tools(),key=lambda x:x.name):
 schema=t.parameters or {"type":"object","properties":{}}
 props=schema.get("properties",{})
 args={p:sample(p,props[p]) for p in schema.get("required",[])}
 args.update(override_tools.get(t.name,{}))
 validate(args,schema)
 meta=catalog[t.name]; avail=[p for p in profiles if p=="full" or t.name in S.profile_tools(p)]
 md += [f"## `{t.name}`","",meta["description"],"",f"Category: **{meta['category']}** · risk: **{P.risk_of(t.name)}** · profiles: {', '.join(avail)}.",""]
 if props:
  md += ["| Argument | Type | Required/default |","|---|---|---|"]
  for k,v in props.items():
   typ=v.get("type") or "union"
   req="required" if k in schema.get("required",[]) else json.dumps(v.get("default"),ensure_ascii=False)
   md.append(f"| `{k}` | {typ} | {req} |")
  md.append("")
 md += ["Example:","```json",json.dumps(args,ensure_ascii=False,separators=(",",":")),"```",""]
 contracts.append({"name":t.name,"schema":schema,"example":args,"risk":P.risk_of(t.name),"profiles":avail})
(ROOT/"docs"/"TOOL_REFERENCE.md").write_text("\n".join(md),encoding="utf-8")
(ROOT/"docs"/"tool-contracts.json").write_text(json.dumps(contracts,ensure_ascii=False,indent=2),encoding="utf-8")
print("Schema examples validated:",len(contracts))
