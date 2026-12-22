"""Offline compatibility, data provenance, static examples, and real MCP wire tests."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from aipc import client_registry as reg

try:
    import tomllib
except ImportError:
    tomllib = None

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "aipc" / "client_registry.json").read_text(encoding="utf-8"))
ROWS = DATA["clients"]


def parse(entry, result):
    if result["format"] == "toml" and tomllib is None:
        pytest.skip("Python 3.11+ for independent TOML parsing")
    doc = (tomllib.loads if result["format"] == "toml" else json.loads)(result["text"])
    t = entry["template"]
    if t == "codex-toml":
        return doc["mcp_servers"]["aipc"]
    if t == "vibe-toml":
        assert doc["mcp_servers"][0]["transport"] == "stdio"
        return doc["mcp_servers"][0]
    if t in ("opencode", "kilo"):
        s = doc["mcp"]["servers"]["aipc"] if t == "opencode" else doc["mcp"]["aipc"]
        assert s["type"] == "local"
        return {"command": s["command"][0], "args": s["command"][1:]}
    key = {"simple":"mcpServers", "mcp-stdio":"mcpServers", "copilot-local":"mcpServers",
           "servers-stdio":"servers", "amp":"amp.mcpServers", "zed":"context_servers"}[t]
    s = doc[key]["aipc"]
    if t in ("mcp-stdio","servers-stdio","copilot-local"):
        assert s["type"] == ("local" if t == "copilot-local" else "stdio")
    return s


def test_catalog_no_dupes_paging_and_evidence():
    page = reg.list_clients(limit=7)
    found = []
    while True:
        assert page["ok"]
        assert all("notes" not in x and "aliases" not in x for x in page["items"])
        found.extend(x["id"] for x in page["items"])
        if page["next_offset"] is None:
            break
        page = reg.list_clients(limit=7, offset=page["next_offset"])
    assert len(set(found)) == len(found) == len(ROWS) >= 50
    assert {r["id"] for r in ROWS} == set(found)
    assert len([r for r in ROWS if r["status"]=="verified-config"]) >= 23
    assert all(r["docs_url"].startswith("https://") for r in ROWS)
    assert len(DATA["directory_sources"])==3
    for r in ROWS:
        for term in (r["id"], r["name"], *r["aliases"]):
            assert reg.client_info(term)["id"] == r["id"]
    assert reg.client_info("VS Code legacy")["id"]=="vscode-local"
    assert reg.client_info("copilot") == {"ok":False,"reason":"unknown_client"}
    assert reg.client_info("RooCode")["lifecycle"] == "archived"
    assert reg.list_clients("augGie")["items"][0]["id"] == "augment"
    x = reg.client_info("codex"); x["hosts"].clear(); x["aliases"].clear()
    assert reg.client_info("codex")["hosts"] and reg.client_info("codex")["aliases"]
    for lim, off in ((True,0),(0,0),(51,0),(1,False),(1,-1)):
        assert reg.list_clients(limit=lim,offset=off)["reason"]=="invalid_page"


@pytest.mark.parametrize("entry", ROWS, ids=lambda r:r["id"])
@pytest.mark.parametrize("profile", reg.SAFE_PROFILES)
def test_all_templates_and_fail_closed(entry, profile):
    binary = r"C:\Program Files (x86)\Программы\AiPC-Core.exe"
    out = reg.preview_client_config(entry["id"], executable=binary, profile=profile)
    assert out["writes_files"] is False
    if entry["template"] is None:
        assert out["reason"] == "no_verified_template" and "text" not in out
        if entry["kind"] == "cloud":
            assert "manual" not in out
        return
    assert out["ok"] and not out["runtime_verified"] and out["config_location"] == entry["config_location"]
    assert not any(word in out["text"] for word in ('"env"', "autoApprove", "alwaysAllow", "full", "http://", "https://"))
    spec = parse(entry,out)
    assert spec["command"]==binary and spec["args"]==["mcp","--profile",profile]


def test_profile_executable_and_missing_template():
    for s in ("full","vision","compact","auto","network","developer ","",True,["workspace"]):
        assert reg.preview_client_config("codex",profile=s)["reason"]=="unsupported_profile"
    for cmd in ("", "cmd.exe","/opt/other/foo.py","aipc --other","relative/aipc",
                "/work/../aipc","//not-local/path/aipc",r"C:\Windows\..\aipc.exe",
                r"C:\Program Files\aipc.exe:extra",r"C:\CON\aipc.exe","$HOME/bin/aipc",
                "%APPDATA%/aipc",r"\\server\tools\aipc.exe","aipc\n",r"C:\tools\aipc.bat",r"C:\tools\AiPC.exe --profile full"):
        assert reg.preview_client_config("codex",executable=cmd)["reason"]=="invalid_aipc_executable"
    for cmd in (r"C:\Program Files\aipc\AiPC-Core.exe","/opt/user's tools/bin/aipc","aipc","aipc.exe"):
        assert reg.preview_client_config("cursor",executable=cmd)["ok"]
    out=reg.preview_client_config("not-a-client",executable="aipc")
    assert out["reason"]=="unknown_client" and "text" not in out and out["manual"]["args"]==["mcp","--profile","workspace"]


def test_default_sidecar_or_same_interpreter(tmp_path, monkeypatch):
    from aipc.desktop_v12 import mcp_command
    expected_bin, expected_args = mcp_command("developer")
    r=reg.preview_client_config("codex", profile="developer")
    s=parse(ROWS[0],r)
    assert [s["command"],*s["args"]] == [expected_bin,*expected_args]
    monkeypatch.setattr(sys,"frozen",True,raising=False); monkeypatch.setattr(sys,"executable",str(tmp_path/"AiPC.exe"))
    assert reg.preview_client_config("codex")["reason"]=="aipc_core_unavailable"
    (tmp_path/"AiPC-Core.exe").touch()
    spec=parse(ROWS[0],reg.preview_client_config("codex"))
    assert spec["command"] == str(tmp_path/"AiPC-Core.exe") and spec["args"] == ["mcp","--profile","workspace"]


def test_shipped_examples_and_first_run(tmp_path,monkeypatch):
    from aipc import __main__ as main
    base=ROOT/"mcp_presets"
    for p in base.iterdir():
        if p.is_file():
            assert "1.0.5.1" not in p.read_text("utf-8")
    old=json.loads((base/"vscode.json").read_text("utf-8")); new=json.loads((base/"vscode-portable.json").read_text("utf-8"))
    assert old["servers"]["aipc"]["type"]=="stdio" and new["mcpServers"]["aipc"]["type"]=="local"
    for f in ("aider.json","amazonq.json","trae.json","nvim.json"):
        assert json.loads((base/f).read_text("utf-8"))=={}
    # Regression: omitting examples on first run shouldn't recreate broad or wrong
    # configs. Redirect the legacy lookup and config home to an isolated directory.
    (tmp_path/"mcp_presets").mkdir()
    monkeypatch.setattr(main,"__file__",str(tmp_path/"aipc"/"__main__.py"))
    monkeypatch.setenv("AIPC_HOME",str(tmp_path/"own-config"))
    monkeypatch.setenv("APPDATA",str(tmp_path/"appdata"))
    monkeypatch.setenv("USERPROFILE",str(tmp_path/"user"))
    main._first_run_setup()
    assert not list((tmp_path/"mcp_presets").iterdir()) and (tmp_path/"own-config"/"config.yaml").is_file()
    assert not (tmp_path/"appdata").exists() and not (tmp_path/"user").exists()


def test_catalog_unavailable():
    with patch.object(reg, "_load",side_effect=FileNotFoundError):
        assert reg.list_clients()["reason"] == reg.client_info("codex")["reason"] == "catalog_unavailable"
        assert reg.preview_client_config("codex",executable="aipc")["reason"]=="catalog_unavailable"


@pytest.mark.parametrize("profile", reg.SAFE_PROFILES)
def test_actual_local_preview_argv_handshake(profile,tmp_path):
    # No vendor app or personal config: start the project's own guarded Core with
    # argv exactly as the rendered Claude JSON specifies, using an isolated home.
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    preview = reg.preview_client_config("claude-code",profile=profile)
    spec = json.loads(preview["text"])["mcpServers"]["aipc"]
    env = {k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","COMSPEC","PATH","PATHEXT","TEMP","TMP")}
    env.update(AIPC_HOME=str(tmp_path),PYTHONDONTWRITEBYTECODE="1",HOME=str(tmp_path),USERPROFILE=str(tmp_path),
               APPDATA=str(tmp_path),LOCALAPPDATA=str(tmp_path))
    async def probe():
        params=StdioServerParameters(command=spec["command"],args=spec["args"],env=env,cwd=str(ROOT))
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                assert (await session.initialize()).serverInfo.name=="AiPC"
                names={t.name for t in (await session.list_tools()).tools}
                assert "python_syntax" in names and not ({"run_cmd","browser_tabs","browser_eval","ssh_exec","capture_screen"} & names)
                reply=await session.call_tool("python_syntax",{"source":"x = 1\n"})
                assert not reply.isError and "valid" in str(reply.content)
                print(f"{profile}: {len(names)} tools; python_syntax OK")
    asyncio.run(asyncio.wait_for(probe(),timeout=60))


def test_menu_open_does_not_install_but_explicit_service_still_can(tmp_path,monkeypatch):
    from aipc import __main__ as main, desktop_v12, installer, maintenance, menu, panic
    seen = []
    def simulated_install():
        seen.append("install")
        return "example-core"
    monkeypatch.setattr(installer, "ensure_installed", simulated_install)
    monkeypatch.setattr(installer, "configure_all_ides", lambda *a, **k: pytest.fail("unselected IDE write"))
    monkeypatch.setattr(installer, "relaunch_as_admin", lambda *a, **k: pytest.fail("unselected UAC"))
    monkeypatch.setattr(installer, "privileged_self_install", lambda *a, **k: pytest.fail("unselected install"))
    monkeypatch.setattr(maintenance, "refresh_update_cache_async", lambda: None)
    monkeypatch.setattr(panic, "start_watcher", lambda: None)
    monkeypatch.setattr(menu, "_menu_log", lambda *a, **k: None)
    monkeypatch.setattr(menu, "pause", lambda: None)
    monkeypatch.setattr(menu, "clear_screen", lambda: None)
    monkeypatch.setattr(menu, "show_card", lambda *a, **k: None)
    monkeypatch.setenv("AIPC_HOME",str(tmp_path/"own-home")); monkeypatch.setenv("APPDATA",str(tmp_path/"ide-home"))
    monkeypatch.setattr(menu,"run_menu",lambda *a,**k: "quit")
    assert main.main([])==0 and not seen and not (tmp_path/"ide-home").exists()
    # Existing operator command remains available on deliberate selection.
    choices=iter((0,"quit"))
    monkeypatch.setattr(menu,"run_menu",lambda *a,**k: next(choices))
    main.service_menu()
    assert seen==["install"] and not (tmp_path/"ide-home").exists()
    monkeypatch.setattr(desktop_v12,"main",lambda: 23)
    assert main.main(["gui"])==23 and seen==["install"]
