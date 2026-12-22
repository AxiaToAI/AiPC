"""Measure compact semantic UI *query CPU time*; synthetic controls, no desktop read.

Run: python tools/bench_semantic_v12.py [--compare previous_semantic_v12.py] [--mcp]
Results are medians over alternating batches in a single process, in microseconds
per call. Not an end-to-end Windows, GPU, LLM or network latency measurement.
"""
from __future__ import annotations

import argparse
import importlib.util
import statistics
import sys
import time
from pathlib import Path


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def fixture(m, mcp=False):
    # The entire provider is replaced before invoking the public entry points.
    m._active = lambda: (996, 117)
    m._TTL = 7200
    def nodes(second=False):
        result = []
        for i in range(1, 257):
            parent = 0 if i == 1 else (1 if i % 16 == 2 else max(2, 2 + ((i - 3) // 16) * 16))
            kind = "window" if i == 1 else ("toolbar" if i % 16 == 2 else "button")
            label = "" if kind != "button" else f"Action {i:03d} · Пример"
            # Already-normalized synthetic controls intentionally cover Unicode.
            if second and i == 154:
                label = "Updated label"
            result.append(m._Node(i, parent, kind, label, "f" if i == 243 else "", (42, i)))
        return tuple(result)
    old, new = nodes(), nodes(True)
    m._capture = lambda _target, _cap: (old, False)
    first = m.semantic_open(256)["snapshot"]
    m._capture = lambda _target, _cap: (new, False)
    second = m.semantic_open(256)["snapshot"]
    cases = {
        "page_default_16": lambda: m.semantic_page(first),
        "page_full_100": lambda: m.semantic_page(first, 96, 100, 8192),
        "page_tight_100": lambda: m.semantic_page(first, 93, 100, 512),
        "find_100": lambda: m.semantic_find(first, role="button", limit=100, budget_bytes=8192),
        "children_16": lambda: m.semantic_children(first, 34),
        "summary_256": lambda: m.semantic_summary(first),
        "diff_one_of_256": lambda: m.semantic_diff(first, second),
    }
    if mcp:
        import asyncio
        from mcp.server.fastmcp import FastMCP
        server = FastMCP("fixture-only")
        server.tool()(m.semantic_page)
        loop = asyncio.new_event_loop()
        def through_mcp():
            # Actual framework dispatch, argument validation and output conversion,
            # no network, native capture or user data.
            blocks = loop.run_until_complete(server.call_tool("semantic_page", {
                "snapshot": first, "start": 96, "limit": 100, "budget_bytes": 8192}))
            return blocks[0].text
        cases["page100_real_mcp"] = through_mcp

    def cold():
        # Include constructing a fresh 256-node observation, opening a handle,
        # and its first 100-row response. No OS, all fields are synthetic.
        m._capture = lambda _target, _cap: (nodes(), False)
        handle = m.semantic_open(256)["snapshot"]
        return m.semantic_page(handle, 96, 100, 8192)
    cases["cold_open_page100"] = cold  # last, since earlier handles will be evicted
    return cases


def guarded(paths: list[Path], root: Path) -> None:
    """Full AiPC local MCP dispatch, the production guard/taint/audit path intact."""
    import asyncio
    import json
    import os
    import tempfile
    from unittest.mock import patch

    sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"AIPC_HOME": home}):
        import aipc
        from aipc import server

        async def run():
            pairs = []
            for j, p in enumerate(paths):
                m = load(p, f"_bench_guarded_{j}")
                m._active = lambda: (996, 117)
                m._capture = lambda *_, m=m: (tuple(
                    m._Node(i, 0 if i == 1 else 1, "window" if i == 1 else "button",
                            "" if i == 1 else f"Action {i:03d} · Пример", "", (42, i))
                    for i in range(1, 257)), False)
                # The sample is synthetic, never asks for desktop capture. Only
                # page reads are timed, through the unmodified public server.
                h = m.semantic_open(256)["snapshot"]
                with patch.object(aipc, "semantic_v12", m, create=True):
                    pairs.append((server.create_server("compact"), h))
            timings = [[] for _ in pairs]
            for i in range(30):  # below production rate cap; no overrides
                equal = []
                for j in (range(len(pairs)) if i % 2 == 0 else reversed(range(len(pairs)))):
                    srv, h = pairs[j]
                    start = time.perf_counter_ns()
                    r = await srv.call_tool("semantic_page", {
                        "snapshot": h, "start": 64 + i, "limit": 100, "budget_bytes": 8192})
                    elapsed = (time.perf_counter_ns() - start) / 1000
                    data = json.loads(r[0].text)
                    assert data["ok"] and data["source"] == "semantic"
                    equal.append(r[0].text)
                    if i >= 4:
                        timings[j].append(elapsed)
                assert len(set(equal)) == 1
            v = [statistics.median(c) for c in timings]
            print("guarded 26 paired samples / median us:", *(round(x, 2) for x in v),
                  f"  {v[0]/v[1]:.2f}x" if len(v) > 1 else "")
        asyncio.run(run())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--mcp", action="store_true", help="Include actual in-process MCP dispatch")
    parser.add_argument("--guarded", action="store_true", help="Run full AiPC policy/audit MCP path only")
    opt = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if opt.guarded:
        guarded(([opt.compare] if opt.compare else []) + [root / "aipc" / "semantic_v12.py"], root)
        return
    fixtures = ([fixture(load(opt.compare, "_bench_before"), opt.mcp)] if opt.compare else [])
    fixtures.append(fixture(load(root / "aipc" / "semantic_v12.py", "_bench_after"), opt.mcp))
    num, batches = 75, 7
    print(f"Python {sys.version.split()[0]} | 256 controls | {batches} batches x {num} | median us/call")
    for case in fixtures[0]:
        funcs = [item[case] for item in fixtures]
        results = [fn() for fn in funcs]
        assert all(r == results[0] for r in results), case
        if isinstance(results[0], dict):
            assert results[0]["ok"], case
        else:
            import json
            assert json.loads(results[0])["ok"], case
        for _ in range(10):
            for fn in funcs:
                fn()
        times = [[] for _ in funcs]
        for batch in range(batches):
            for j in (range(len(funcs)) if batch % 2 == 0 else reversed(range(len(funcs)))):
                start = time.perf_counter_ns()
                for _ in range(num):
                    funcs[j]()
                times[j].append((time.perf_counter_ns() - start) / (num * 1000))
        v = [statistics.median(c) for c in times]
        print(f"{case:18}", "  ".join(f"{i:8.2f}" for i in v),
              f"  {v[0]/v[1]:.2f}x" if len(v) > 1 else "")


if __name__ == "__main__":
    main()
