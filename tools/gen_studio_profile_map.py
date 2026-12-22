"""Generate compact offline Studio metadata after regenerating docs/tool-contracts.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    contract = json.loads((root / "docs" / "tool-contracts.json").read_text(encoding="utf-8"))
    profiles = sorted({profile for row in contract for profile in row["profiles"]})
    groups = {p: sorted(row["name"] for row in contract if p in row["profiles"]) for p in profiles}
    output = root / "aipc" / "art" / "studio-profiles.json"
    payload = json.dumps(groups, sort_keys=True, separators=(",", ":")) + "\n"
    if args.check:
        return int(not output.is_file() or output.read_text(encoding="utf-8") != payload)
    output.write_text(payload, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
