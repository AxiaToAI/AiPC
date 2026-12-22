"""Defensive checks using synthetic data; no shell, network, desktop or target processes."""
import json
from pathlib import Path

import pytest

from aipc import diagnostics_v12 as D, policy as P
from aipc.audit import log_event, mask_secrets, tail_events
from aipc.config import config_path, load_config, peek_config, save_config


@pytest.mark.parametrize("mode", ["ask", "auto", "read-only", "", "unexpected"])
def test_mode_denies_unknown(mode):
    assert P.mode_denial("unregistered_fixture", mode)
    assert bool(P.mode_denial("fs_read", mode)) == (mode not in {"ask", "auto", "read-only"})


def test_all_registered_non_reads_denied_in_readonly():
    for name, risk in P.TOOL_RISK.items():
        assert bool(P.mode_denial(name, "read-only")) == (risk != "read")
    for name in ("notify_user", "net_check", "web_search_pc", "audio_listen",
                 "ask_user", "open_app", "download_file", "fs_move"):
        assert P.mode_denial(name, "read-only")


def test_registry_validation_atomic(monkeypatch):
    monkeypatch.setattr(P, "TOOL_RISK", dict(P.TOOL_RISK))
    with pytest.raises(ValueError):
        P.register_trusted_tools({"fixture_read": "read", "fs_write": "read"})
    assert "fixture_read" not in P.TOOL_RISK
    P.register_trusted_tools({"fixture_read": "read"})
    assert not P.mode_denial("fixture_read", "read-only")


def test_allowlist_is_segment_local_and_matches_tokens(monkeypatch):
    monkeypatch.setattr(P, "safety_cfg", lambda: {"cmd_allowlist": ["report", "version short"]})
    assert P.cmd_allowlisted("report alpha && version short beta")
    assert not P.cmd_allowlisted("reporting")
    assert not P.cmd_allowlisted("report alpha && version extended")
    assert not P.cmd_allowlisted("other | report")
    assert not P.cmd_allowlisted("report > output")
    assert not P.cmd_allowlisted("report;")
    assert not P.cmd_allowlisted("report " + "x" * 4096)


def test_malformed_config_is_preserved_and_fails_readonly(monkeypatch, tmp_path):
    p = config_path()
    for content in ("mode: strange\n", "safety: wrong-shape\n", "["):
        p.write_text(content, encoding="utf-8")
        assert P.load_mode() == "read-only"
        assert p.read_text(encoding="utf-8") == content
    p.unlink()
    assert P.load_mode() == "ask"


def test_peek_has_no_side_effects_and_no_mutable_defaults(monkeypatch, tmp_path):
    home = tmp_path / "not-created"
    monkeypatch.setenv("AIPC_HOME", str(home))
    cfg = peek_config()
    assert cfg["mode"] == "ask" and not home.exists()
    cfg["safety"]["deny_paths"].append("local-test")
    assert "local-test" not in peek_config()["safety"]["deny_paths"]
    assert not home.exists()


def test_explicit_project_path_denies_policy_state_ancestors_and_links(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "notes.txt").write_text("demo", encoding="utf-8")
    assert P.resolve_workspace_path(str(project), "notes.txt") == project / "notes.txt"
    assert P.resolve_workspace_path(str(project), "planned.txt", must_exist=False) == project / "planned.txt"
    with pytest.raises((ValueError, FileNotFoundError)):
        P.resolve_workspace_path(str(project), "../other")
    with pytest.raises(ValueError):
        P.resolve_workspace_path(str(project), str(tmp_path / "outside.txt"))
    with pytest.raises(ValueError):
        P.resolve_workspace_path(str(Path.home()), ".")
    assert not P.check_path_allowed(str(config_path()))[0]
    hidden = project / ".git"
    hidden.mkdir()
    assert not P.check_path_allowed(str(hidden))[0]
    assert not P.check_path_allowed(str(hidden / "any.file"))[0]
    link = project / "alias"
    try:
        link.symlink_to(hidden, target_is_directory=True)
    except OSError:
        pytest.skip("symlink not available")
    assert not P.check_path_allowed(str(link))[0]
    with pytest.raises(ValueError):
        P.resolve_workspace_path(str(project), "alias")


def test_audit_writes_metadata_only_and_omits_old_contents():
    cfg = load_config()
    cfg["mode"] = "ask"
    save_config(cfg)
    log_event("fs_write", {"text": "ordinary private draft"}, note="ordinary private note")
    p = config_path().parent / "audit.log"
    assert "ordinary private" not in p.read_text(encoding="utf-8")
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"tool":"fs_read", "ok":True, "args":"ordinary old draft",
                            "note":"ordinary old private note"})+"\n")
    assert "ordinary" not in json.dumps(tail_events(10))
    assert "demo123456" not in mask_secrets("bearer demo123456")
    assert "synthetic123" not in mask_secrets("hf_synthetic123")
    assert "fixture-value" not in mask_secrets(json.dumps({"token": "fixture-value"}))


def test_diagnostics_config_does_not_echo_user_content(monkeypatch, tmp_path):
    home = tmp_path / "diagnostic-home"
    monkeypatch.setenv("AIPC_HOME", str(home))
    for fn in (D.diag_release, D.diag_runtime, D.diag_dependencies, D.diag_permissions,
               D.diag_approval_deadlines, D.diag_call_limits, D.diag_untrusted_policy,
               D.diag_workspace_status, D.diag_clock):
        assert fn()["ok"]
    assert not home.exists()
    monkeypatch.setenv("AIPC_WORKSPACE_DIR", "private-workspace-name")
    assert D.diag_workspace_status()["path_provided"] is True
    assert "private" not in json.dumps(D.diag_workspace_status())
    assert len({f.__name__ for f in D.TOOLS}) == 15


def test_diagnostics_calculate_and_bound_inputs():
    assert D.diag_context_budget(8000, 6200, 2200)["over_by_tokens"] == 400
    assert D.diag_raw_frame_size(1920,1080,4)["bytes_per_frame"] == 8294400
    assert D.diag_viewport_fit(1920,1080,640,640)["height"] == 360
    assert D.diag_transfer_budget(1000,60)["bytes_per_second"] == 60000
    assert D.diag_frame_interval(60)["milliseconds_per_frame"] == 16.6667
    assert D.diag_timestamp(0)["utc"] == "1970-01-01T00:00:00Z"
    assert not D.diag_dependencies("non-project-package")["ok"]
    assert not D.diag_viewport_fit(True, 40, 100, 100)["ok"]
    assert not D.diag_transfer_budget(100, float("nan"))["ok"]
    assert not D.diag_context_budget(0, 600, 4)["ok"]


def test_integrated_unknown_never_runs(monkeypatch):
    from aipc import server as S
    monkeypatch.setattr("aipc.policy.load_mode", lambda: "auto")
    calls = []
    got = S._wrap("fixture_missing", lambda: calls.append(1) or {"ok": True})
    assert got["ok"] is False and calls == []


def test_timed_subject_covers_all_arguments():
    from aipc.server import _grant_subject
    prefix = "A" * 1000
    assert _grant_subject((), {"text": prefix+"B"}) != _grant_subject((), {"text": prefix+"C"})
    assert _grant_subject((), {"b": 1, "a": 2}) == _grant_subject((), {"a": 2, "b": 1})


def test_sensitive_input_requires_person_in_auto_even_with_existing_grant(monkeypatch):
    from aipc import server as S
    monkeypatch.setattr(S, "_active_window_title", lambda: "KeePassXC - test fixture")
    monkeypatch.setattr(P, "is_allowed_timed", lambda key: True)
    assert S._needs_server_confirm("auto", "mouse_click", "interact", "fixture")[0] is True
    monkeypatch.setattr(S, "_active_window_title", lambda: "")
    assert S._needs_server_confirm("auto", "type_text", "interact", "fixture")[0] is True


def test_timed_grants_bounded_even_for_bad_local_data():
    import time
    p = P._allow_path()
    valid = P.allow_key("fixture", "1")
    endless = P.allow_key("fixture", "2")
    many = {f"{i:024x}": time.time() + i + 10 for i in range(300)}
    p.write_text(json.dumps({**many, valid: time.time() + 3000, endless: 1e99}), encoding="utf-8")
    assert P.is_allowed_timed(valid) and not P.is_allowed_timed(endless)
    assert len(P._load_allows()) == P._MAX_ALLOWS
    p.write_text("x" * 100000, encoding="utf-8")
    assert not P.is_allowed_timed(valid)
    P.grant_timed(valid, 1000000)
    assert P.is_allowed_timed(valid)
    assert P._load_allows()[valid] <= time.time() + 86400


def test_review_surfaces_are_not_ordinary_windows():
    for title in ("AiPC | Review before sharing", "AiPC   | Selection",
                  "AiPC: разрешить действие?", "AiPC: требуется решение"):
        assert P.window_is_consent_surface(title) and P.window_is_sensitive(title)
    assert not P.window_is_consent_surface("Kinetra Launcher")
