"""Configuration fast path preserves live safety settings and isolation."""
import os
from pathlib import Path
from aipc import config, policy

def test_fast_path_reloads_immediate_atomic_replacement(monkeypatch, tmp_path):
    monkeypatch.setenv("AIPC_HOME", str(tmp_path))
    current = config.load_config()
    current["mode"] = "auto"
    config.save_config(current)
    assert policy.load_mode() == "auto"
    current["mode"] = "read-only"
    config.save_config(current)
    assert policy.load_mode() == "read-only"

def test_fast_path_never_returns_shared_mutable_state(monkeypatch, tmp_path):
    monkeypatch.setenv("AIPC_HOME", str(tmp_path))
    current = config.load_config()
    config.save_config(current)
    a = config.load_config()
    a["safety"]["deny_paths"].clear()
    b = config.load_config()
    assert b["safety"]["deny_paths"]

def test_external_edit_and_corruption_take_effect_next_call(monkeypatch, tmp_path):
    monkeypatch.setenv("AIPC_HOME", str(tmp_path))
    p = tmp_path / "config.yaml"
    p.write_text("mode: auto\nsafety:\n  version: 4\n", encoding="utf-8")
    assert policy.load_mode() == "auto"
    p.write_text("mode: read-only\nsafety:\n  version: 4\n", encoding="utf-8")
    assert policy.load_mode() == "read-only"
    p.write_text("[", encoding="utf-8")
    assert policy.load_mode() == "read-only"
    assert p.read_text() == "["
    p.unlink()
    assert policy.load_mode() == "ask"

def test_different_home_has_no_cached_policy(monkeypatch, tmp_path):
    for name, mode in (("x", "auto"),("y", "read-only"),("x", "auto")):
        home = tmp_path / name
        home.mkdir(exist_ok=True)
        p = home / "config.yaml"
        if not p.exists():
            p.write_text(f"mode: {mode}\nsafety:\n  version: 4\n", encoding="utf-8")
        monkeypatch.setenv("AIPC_HOME", str(home))
        assert policy.load_mode() == mode

def test_parser_failure_never_reuses_previous_auto(monkeypatch, tmp_path):
    monkeypatch.setenv("AIPC_HOME", str(tmp_path))
    p = config.config_path()
    p.write_text("mode: auto\nsafety:\n  version: 4\n", encoding="utf-8")
    assert policy.load_mode() == "auto"
    p.write_text("mode: ask\nsafety:\n  version: 4\n", encoding="utf-8")
    def fail(_path, _sig):
        raise OSError("permission lost")
    monkeypatch.setattr(config, "_parse_config", fail)
    assert policy.load_mode() == "read-only"
