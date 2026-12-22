"""Offline catalog filtering must describe the actual signed-off tool contracts."""
import json
from pathlib import Path

from aipc.desktop_glass import Bridge, profile_index
from aipc.desktop_v12 import load_tools


def test_profile_index_matches_release_contracts_and_no_reads_on_save():
    root = Path(__file__).parents[1]
    contract = json.loads((root / "docs" / "tool-contracts.json").read_text(encoding="utf-8"))
    bridge = Bridge({"language": "en"})
    payload = bridge._view()
    assert payload["rtl"] is False
    for p, names in payload["profileTools"].items():
        assert sorted(names) == sorted(t["name"] for t in contract if p in t["profiles"])
    assert profile_index(load_tools()[:-1]) == {}


def test_status_distinguishes_active_profile_from_next_saved_preference(monkeypatch):
    from types import SimpleNamespace
    bridge=Bridge({"language":"en","ui":{"desktop_profile":"minimal"}})
    bridge._guarded=True
    bridge._window=SimpleNamespace(create_confirmation_dialog=lambda *_: True)
    monkeypatch.setattr(bridge._conn, "connect", lambda _: True)
    assert bridge.connect_local(bridge._ticket)["profile"]=="minimal"
    bridge._cfg["ui"]["desktop_profile"]="full"
    bridge._conn.events.put(("connected",12))
    assert bridge.status(bridge._ticket)["profile"]=="minimal"
    assert bridge._view()["profile"]=="full"
    bridge._conn.events.put(("closed",None))
    assert bridge.status(bridge._ticket)["profile"] is None


def test_malformed_theme_config_falls_back_to_light():
    assert Bridge({"ui": 42})._view()["theme"] == "light"
