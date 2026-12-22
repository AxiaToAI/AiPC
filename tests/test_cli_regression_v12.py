from aipc import __version__
from aipc.__main__ import main

def test_version_and_help_reachable(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == __version__
    assert main(["--help"]) == 0
    assert "aipc mcp" in capsys.readouterr().out

def test_unknown_command_returns_failure(capsys):
    assert main(["not-a-command"]) == 1
    assert "not-a-command" in capsys.readouterr().out

def test_portable_companion_no_auto_install(monkeypatch, capsys):
    import sys
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    monkeypatch.setattr(sys,"executable",r"C:\portable\AiPC-Core.exe")
    assert main([]) == 0
    assert "AiPC.exe" in capsys.readouterr().out
    assert main(["install"]) == 2
