import asyncio
import json
from aipc import server as S, policy as P

def test_registered_and_profiles():
    full=S.create_server("full")
    tools=full._tool_manager.list_tools()
    names={t.name for t in tools}
    assert len(names)==len(tools)>=150
    assert all(not P.mode_denial(n,"ask") for n in names)
    assert P.mode_denial("totally_unknown","auto")
    assert S.profile_tools("compact") < names
    profile=S.create_server("compact")
    assert len(profile._tool_manager.list_tools()) == len(S.profile_tools("compact"))
    assert "run_cmd" not in S.profile_tools("compact")
    def schema_bytes(s):return sum(len(json.dumps(t.parameters,ensure_ascii=False)) for t in s._tool_manager.list_tools())
    assert schema_bytes(profile)<schema_bytes(full)/3

def test_registry_invocation():
    m=S.create_server("full")
    out=asyncio.run(m.call_tool("python_syntax",{"source":"x=1"}))
    assert "valid" in str(out)
    out=asyncio.run(m.call_tool("tool_context_size",{"text":"é"}))
    assert "text_bytes" in str(out)

def test_capture_consent(monkeypatch):
    assert S._needs_server_confirm("auto","audio_listen","mutate","summary")[0]
    assert S._needs_server_confirm("read-only","semantic_open","read","summary")[0]
    monkeypatch.setattr(S,"_active_window_title",lambda:"")
    assert S._needs_server_confirm("auto","focus_type","interact","summary")[0]
