"""Desktop unit tests; real Tk smoke is explicitly skipped when no display exists."""

import asyncio
import sys
import types
from contextlib import asynccontextmanager

import pytest

from aipc import desktop_v12 as d
from aipc import i18n


def test_catalog_is_static_parsed_metadata():
    tools = d.load_tools()
    assert len(tools) >= 150
    assert len({x.name for x in tools}) == len(tools)
    t = next(x for x in tools if x.name == "tool_catalog")
    assert t.category and t.access and t.description
    assert t in d.filter_tools(tools, "tool_cat", t.category)
    assert not d.filter_tools(tools, "tool_cat", "nonexistent")
    assert len(d.filter_tools(tools, "")) == len(tools)


@pytest.mark.parametrize("bad", ["{", "[3]", "null", '{"tools":[{},3]}'])
def test_bad_catalog(tmp_path, bad):
    path = tmp_path / "manifest.json"
    path.write_text(bad)
    assert d.load_tools(path) == ()


def test_saving_preferences_cannot_grant_permissions():
    cfg = {
        "language": "ru",
        "lang": "ru",
        "mode": "read-only",
        "safety": {"require_confirm": True},
        "ui": {"theme": "amber"},
    }
    new = d.apply_preferences(cfg, "de", "developer", "light")
    assert new["mode"] == cfg["mode"] and new["safety"] == cfg["safety"]
    assert "lang" not in new and cfg["lang"] == "ru" and cfg["ui"] == {"theme": "amber"}
    assert d.preferences(new) == ("de", "developer", "light")
    assert d.preferences({"ui": ["bad"]}) == ("en", "compact", "dark")
    for args in [
        ("xx", "compact", "dark"),
        ("en", "--bad", "dark"),
        ("en", "compact", "red"),
    ]:
        with pytest.raises(ValueError):
            d.apply_preferences({}, *args)


def test_cmd_profile_is_exact_and_passed_without_shell(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    exe, args = d.mcp_command("semantic")
    assert exe == sys.executable and args == [
        "-m",
        "aipc",
        "mcp",
        "--profile",
        "semantic",
    ]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "AiPC.exe"))
    with pytest.raises(FileNotFoundError):
        d.mcp_command("compact")
    companion = tmp_path / "AiPC-Core.exe"
    companion.write_bytes(b"not executed")
    assert d.mcp_command("compact") == (str(companion), ["mcp", "--profile", "compact"])
    with pytest.raises(ValueError):
        d.mcp_command("full;run")


def test_connection_discovers_only_no_tool_calls(monkeypatch):
    import mcp
    from mcp.client import stdio

    c = d.Connection()
    calls = []

    @asynccontextmanager
    async def transport(params, errlog=None):
        calls.append(("open", params.args[-1]))
        yield "r", "w"
        calls.append(("close",))

    class Session:
        def __init__(self, r, w):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def initialize(self):
            calls.append(("initialize",))

        async def list_tools(self):
            calls.append(("list",))
            return types.SimpleNamespace(tools=["a", "b"])

    monkeypatch.setattr(mcp, "ClientSession", Session)
    monkeypatch.setattr(stdio, "stdio_client", transport)
    assert c.connect("minimal")
    try:
        # Wait for the actual handshake event rather than guessing a delay.
        # Windows Python 3.11 may run a 10 ms timer before the connected event.
        assert c.events.get(timeout=3) == ("connected", 2)
    finally:
        c.disconnect()
        c.worker.join(3)
    assert not c.worker.is_alive() and calls == [
        ("open", "minimal"),
        ("initialize",),
        ("list",),
        ("close",),
    ]
    assert c.events.get_nowait() == ("closed", None)


def test_diagnostics_only_local_metadata():
    checks = d.local_checks(d.load_tools(), "ask")
    assert len(checks) == 5
    assert all(len(entry) == 3 and type(entry[1]) is bool for entry in checks)
    assert not d.local_checks((), "unexpected")[2][1]


def test_gui_copy_all_languages():
    for lang, _ in i18n.available_languages():
        for key in (
            *d.TITLES.values(),
            *("desktop." + v for v in d.DESCRIPTIONS.values()),
        ):
            assert i18n.t(key, lang=lang) != key


def test_live_gui_smoke_without_starting_mcp(monkeypatch):
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip("no graphical display: " + str(e))
    monkeypatch.setattr(
        d.Connection,
        "connect",
        lambda *_: pytest.fail("GUI launched a background service"),
    )
    try:
        root.withdraw()
        app = d.Desktop(root, cfg={"language": "en"})
        for lang in ("en", "ru"):
            app.lang = lang
            for appearance in ("dark", "light"):
                app.theme = appearance
                app._shell()
                for page in d.PAGES:
                    app.goto(page)
                    root.update_idletasks()
                    assert app.content.winfo_children()
        assert app.active == "idle" and app.conn.worker is None
    finally:
        root.destroy()


def test_offline_glass_view_is_self_contained_no_active_droplet_or_remote_fetch():
    import re
    from html.parser import HTMLParser

    from aipc import desktop_glass as glass

    bridge = glass.Bridge({"language": "en"})
    html = glass.assemble(bridge._view(), bridge._ticket)
    assert (
        bridge._view()["theme"] == "light" and "tool-rail" in html and "ic-pc" in html
    )

    class Inspect(HTMLParser):
        def handle_starttag(self, tag, attrs):
            at = dict(attrs)
            assert not any(
                c in (at.get("class") or "").split()
                for c in ("drop", "drop-stage", "icon-droplet", "dock-droplet", "dock")
            )
            assert at.get("id") != "dropButton"
            if tag == "img":
                # Only the five byte-for-byte packaged, inert poster images.
                # This does not allow network/file URLs, arbitrary data content,
                # srcsets, handlers, navigation targets or renderer capability.
                import base64
                from pathlib import Path
                key = at.get("data-poster")
                assert key in ("home", "catalog", "diagnostics", "activity", "settings")
                art = Path(glass.__file__).parent / "art" / f"poster-{key}.webp"
                expected = "data:image/webp;base64," + base64.b64encode(art.read_bytes()).decode("ascii")
                assert at.get("src") == expected
                assert not any(k in at for k in ("href", "srcdoc", "srcset"))
                assert not any(k.lower().startswith("on") for k in at)
            if tag in ("script", "iframe", "link"):
                assert not any(k in at for k in ("src", "href", "srcdoc"))

    Inspect().feed(html)
    assert (
        "font/woff2;base64," in html
        and "connect-src 'none'" in html
        and "script-src 'nonce-" in html
    )
    assert "unsafe-eval" not in html and "new Function(" not in html
    assert "navigator.mediaDevices" not in html and ".innerHTML" not in html
    assert (
        len(bridge._view()["tools"]) == 151
        and tuple(bridge._view()["languages"]) == tuple(glass.i18n.available_languages())
        and len(bridge._view()["languages"]) >= 20
    )
    assert not re.search(r'url\(["\']?(?:https?:|file:|assets/)', html, re.IGNORECASE)


def test_js_payload_escapes_markup_and_grants_no_ambient_access():
    import json

    from aipc import desktop_glass as g

    b = g.Bridge()
    body = g.assemble({"nested": "</script><img src=x>"}, "abc")
    assert "\\u003c/script" in body
    packet = {
        "type": "aipc-v1",
        "id": 3,
        "method": "status",
        "args": [],
        "ticket": b._ticket,
    }

    def send(**v):
        return g.dispatch_message(b, json.dumps({**packet, **v}), "about:blank")

    assert send()["error"] == "PermissionError"
    b._guarded = True
    assert send()["result"]["state"] == "idle"
    assert send(ticket="bogus")["error"] == "PermissionError"
    for origin in (
        "https://example.test/",
        "file:///C:/demo.html",
        "about:blank#hidden",
        "javascript:1",
        "data:foo",
    ):
        assert (
            not g.allow_navigation(origin)
            and g.dispatch_message(b, json.dumps(packet), origin) is None
        )
    assert (
        send(method="run_cmd") is None
        and send(method="__dict__") is None
        and send(args=["no"]) is None
    )
    assert (
        send(method="save_preferences", args=["en", "invalid", "light"])["error"]
        == "ValueError"
    )
    assert (
        send(id=True) is None
        and send(id=-1) is None
        and send(method=["status"]) is None
    )


def test_gui_never_starts_without_explicit_native_confirm(monkeypatch):
    from types import SimpleNamespace

    from aipc import desktop_glass as g

    bridge = g.Bridge({})
    bridge._guarded = True
    bridge._window = SimpleNamespace(create_confirmation_dialog=lambda *x: False)
    monkeypatch.setattr(
        bridge._conn, "connect", lambda *_: pytest.fail("must require confirmation")
    )
    assert bridge.connect_local(bridge._ticket)["state"] == "idle"


def test_glass_metadata_only_activity(monkeypatch):
    from aipc import audit
    from aipc import desktop_glass as g

    b = g.Bridge()
    b._guarded = True
    monkeypatch.setattr(
        audit,
        "tail_events",
        lambda n: [
            {
                "ts": "2026-01-01T10:00:00",
                "tool": "read_text",
                "ok": True,
                "args": "secret!",
            }
        ],
    )
    result = b.activity(b._ticket)
    assert result == [("2026-01-01 10:00:00", "read_text", True)]


def test_navigation_admits_exact_generated_initial_document_once_only():
    import base64

    from aipc.desktop_glass import InitialDocument, allow_navigation

    html = "<!doctype html><h1>Проверка</h1>"
    encoded = base64.b64encode(html.encode()).decode()
    expected = "data:text/html;base64," + encoded
    for bad in (
        "https://example.test/",
        "data:text/html;base64," + encoded[:-4] + "AAAA",
        "data:text/plain;base64," + encoded,
        "data:text/html,%3Cscript%3E",
        expected + "#other",
    ):
        gate = InitialDocument(html)
        assert not gate.allow(bad)
        assert not gate.allow(expected, user_initiated=True)
        assert not gate.allow(expected, redirected=True)
        assert gate.allow(expected)
        assert not gate.allow(expected) and not gate.allow("about:blank")
        assert not allow_navigation(expected)  # message origin never accepts data URIs
    gate = InitialDocument(html)
    assert gate.allow("about:blank") and not gate.allow(expected)


def test_guarded_maximize_toggles_real_window_api_and_reads_actual_state():
    import json
    from types import SimpleNamespace
    from aipc import desktop_glass as g

    bridge = g.Bridge({})
    native = SimpleNamespace(WindowState="Normal")
    calls = []

    def switch(state):
        native.WindowState = state
        calls.append(state)

    bridge._window = SimpleNamespace(
        native=native,
        maximize=lambda: switch("Maximized"),
        restore=lambda: switch("Normal"),
    )
    packet = dict(type="aipc-v1", id=4, method="toggle_maximize", args=[], ticket=bridge._ticket)
    def send(origin="about:blank", **over):
        return g.dispatch_message(bridge, json.dumps({**packet, **over}), origin)
    assert send()["error"] == "PermissionError"
    bridge._guarded=True
    assert send(origin="https://invalid.test") is None
    assert send(args=["other"]) is None
    assert send(ticket="bad")["error"] == "PermissionError"
    assert not calls
    assert send()["result"] is True
    assert send(method="status")["result"]["maximized"] is True
    native.WindowState="Normal"  # user restored with the native window manager
    assert send(method="status")["result"]["maximized"] is False
    assert send()["result"] is True
    assert send()["result"] is False
    assert calls == ["Maximized","Maximized","Normal"]
