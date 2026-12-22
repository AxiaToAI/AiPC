"""Execute only pure examples; never touch devices/network or user files."""
import json
from pathlib import Path
import pytest
from aipc import server

EXAMPLES = {item["name"]: item["example"] for item in json.loads(
    (Path(__file__).resolve().parents[1] / "docs" / "tool-contracts.json").read_text(encoding="utf-8")
)}
PURE = [(name, fn) for name, (fn, group, risk, _) in server._extension_registry().items()
        if group in ("workspace", "developer") and risk == "read" and not name.startswith("workspace_")]

@pytest.mark.parametrize("name,fn", PURE, ids=[name for name, _ in PURE])
def test_pure_example(name, fn):
    result = fn(**EXAMPLES[name])
    assert isinstance(result, dict)
    assert result.get("ok", True) is not False
    assert not result.get("error")
