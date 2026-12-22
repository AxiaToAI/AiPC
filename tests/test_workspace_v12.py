"""Public contract and boundary checks; also runnable with python -m unittest discover."""

import inspect
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aipc import workspace_v12 as w


class WorkspaceTools(unittest.TestCase):
    def setUp(self):
        # macOS default temp resolves under protected /private/var; Windows
        # default temp lives under protected AppData. Use a disposable project
        # directory in the checkout, never weaken production path policy.
        self.temp = tempfile.TemporaryDirectory(prefix="aipc-workspace-test-",
                dir=Path(__file__).resolve().parents[1])
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "demo"
        self.root.mkdir()
        (base / "home").mkdir()
        self.ctx = patch.dict(
            os.environ,
            {
                w.WORKSPACE_ENV: str(self.root),
                "AIPC_HOME": str(base / ".aipc"),
                "USERPROFILE": str(base / "home"),
                "HOME": str(base / "home"),
            },
        )
        self.ctx.start()
        self.addCleanup(self.ctx.stop)
        (self.root / "example.md").write_bytes(b"one\r\ntwo\n\tthree\n")
        (self.root / "other.md").write_text("one\ntwo\nfour\n", encoding="utf-8")

    def test_examples_all_registered(self):
        examples = {
            "workspace_excerpt": (["example.md", 2, 1], {"text": "two"}),
            "workspace_format": (["example.md"], {"crlf": 1, "lf": 2, "tab_indented": 1}),
            "workspace_compare": (["example.md", "other.md"], {"equal": False}),
            "text_metrics": (["猫 hi\n"], {"characters": 5, "bytes": 7, "words": 2}),
            "text_find_lines": (["AA\nb\naa", "aa", False, 1], {"hits": 2, "truncated": True}),
            "text_chunk": (
                ["abc", 1, 100],
                {"text": "bc", "start": 1, "end": 3, "next_offset": None},
            ),
            "text_reflow": (
                ["short   text\nacross\n\nnext", 10],
                {"text": "short text\nacross\n\nnext"},
            ),
            "text_replace_preview": (["x x x", "x", "y", 2], {"replacements": 2}),
            "text_term_frequency": (["À à a", 1], {"terms": [{"term": "à", "count": 2}]}),
            "text_unique_lines": (["A\na\nb", True], {"removed": 1, "text": "A\nb"}),
            "text_whitespace_audit": (
                ["clean\n bad  \n"],
                {"trailing": {"count": 1, "lines": [2]}},
            ),
            "table_shape": (
                ['name,n\n"a,b",3\nx,'],
                {"columns": ["name", "n"], "rows": 2, "empty_cells": 1},
            ),
            "table_select": (["a,b\n1,2\n3,4", ["b"], 2, 1], {"rows": [["4"]]}),
            "table_column_profile": (
                ["a,b\nx,0\nx,1", "a"],
                {"distinct": 1, "top": [{"value": "x", "count": 2}]},
            ),
            "table_group_sum": (
                ["a,b\nx,2\ny,4\nx,3", "a", "b"],
                {
                    "groups": [
                        {"group": "x", "sum": 5.0, "rows": 2},
                        {"group": "y", "sum": 4.0, "rows": 1},
                    ]
                },
            ),
            "table_key_check": (
                ["k,q\nx,a\nx,b\n,c", "k"],
                {"valid": False, "blank_rows": [3], "duplicate_rows": [2]},
            ),
            "table_to_records": (["x;y\na;b", ";"], {"records": [{"x": "a", "y": "b"}]}),
            "json_structure": (
                ['{"a":["x",1]}'],
                {"root": "object", "max_depth": 2, "keys": ["a"]},
            ),
            "json_pointer": (['{"~/":[2]}', "/~0~1/0"], {"value": 2}),
            "json_changes": (
                ['{"b":true}', '{"b":1,"s":2}'],
                {
                    "count": 2,
                    "changes": [{"path": "/b", "op": "replace"}, {"path": "/s", "op": "add"}],
                },
            ),
            "json_merge_preview": (
                ['{"a":{"b":1},"d":3}', '{"a":{"c":2},"d":null}'],
                {"preview": {"a": {"b": 1, "c": 2}}},
            ),
            "number_summary": ([[1, 2, 3]], {"mean": 2.0, "median": 2}),
            "unit_convert": ([1, "MiB", "KiB"], {"value": 1024.0}),
            "series_changes": ([[0, 4, 2]], {"delta": [4, -2], "percent": [None, -50.0]}),
            "weighted_average": ([[1, 5], [1, 3]], {"average": 4}),
            "date_offset": (["2024-02-28", 1], {"date": "2024-02-29", "iso_weekday": 4}),
            "date_span": (["2025-01-03", "2025-01-07"], {"days": 4, "weekdays": 2}),
            "iso_week_dates": ([2020, 53], {"monday": "2020-12-28", "sunday": "2021-01-03"}),
        }
        self.assertEqual(set(examples), set(w.TOOLS))
        self.assertEqual(set(w.TOOL_META), set(w.TOOLS))
        for name, (args, expected) in examples.items():
            with self.subTest(tool=name):
                fn = w.TOOLS[name]
                self.assertEqual(inspect.signature(fn).return_annotation, "dict")
                self.assertEqual(w.TOOL_META[name]["risk"], "read")
                got = fn(*args)
                self.assertTrue(got["ok"], got)
                self.assertTrue(got["untrusted"])
                for key, val in expected.items():
                    self.assertEqual(got[key], val)

    def test_input_and_output_budgets(self):
        self.assertFalse(w.text_metrics("A" * (w.TEXT + 1))["ok"])
        self.assertTrue(w.text_unique_lines("A" * 10000)["truncated"])
        self.assertFalse(w.workspace_excerpt("example.md", True, 1)["ok"])
        self.assertFalse(w.table_select("x\n" + "A" * 20000, ["x"])["ok"])
        self.assertFalse(w.table_shape("a,b\n1")["ok"])
        self.assertFalse(w.table_shape("x,x\n1,2")["ok"])
        self.assertFalse(w.table_shape("a\n" + "row\n" * 513)["ok"])
        self.assertFalse(w.json_structure("[" * 34 + "0" + "]" * 34)["ok"])
        self.assertFalse(w.json_structure("[" * 2500 + "0" + "]" * 2500)["ok"])
        self.assertFalse(w.json_structure('{"x":1,"x":1}')["ok"])
        self.assertFalse(w.json_structure("[1e999]")["ok"])
        self.assertFalse(w.json_pointer("[1]", "/00")["ok"])
        self.assertFalse(w.json_pointer("{}", "/~2")["ok"])
        self.assertFalse(w.text_replace_preview("a" + "\na" * 600, "a", "b")["ok"])
        self.assertFalse(w.number_summary([float("nan")])["ok"])
        self.assertFalse(w.weighted_average([1], [0])["ok"])
        self.assertFalse(w.unit_convert(2, "s", "F")["ok"])
        self.assertFalse(w.date_span("2025-02-05", "2024-01-01")["ok"])
        self.assertFalse(w.date_offset("2025-02-29", 0)["ok"])
        self.assertFalse(w.iso_week_dates(2021, 53)["ok"])

    def test_find_returns_a_relevant_context_with_unicode_positions(self):
        prefix = "ß" * 173
        line = prefix + "Straße\tand the rest"
        result = w.text_find_lines(f"first\n{line}", "STRASSE", False)
        row = result["rows"][0]
        self.assertEqual(row["line"], 2)
        self.assertIn("Straße", row["snippet"])
        self.assertEqual(line[row["start_column"] - 1:][:160], row["snippet"])
        self.assertEqual(w.text_find_lines("ß" * 120 + "x", "X", False)["rows"],
                         [{"line": 1, "snippet": "ß" * 120 + "x"}])
        many = w.text_find_lines("x\n" * 12000, "x", True, 2)
        self.assertEqual((many["hits"], len(many["rows"]), many["truncated"]), (12000, 2, True))

    def test_csv_excel_bom_and_exact_row_limit(self):
        text = '\ufeffid;note\r\n1;"read\r\nthis"\r\n'
        got = w.table_select(text, ["id", "note"], delimiter=";")
        self.assertEqual(got["rows"], [["1", "read\r\nthis"]])
        self.assertEqual(w.table_shape("id\n" + "1\n" * 512)["rows"], 512)
        self.assertEqual(w.table_shape("id\n" + "1\n" * 513)["reason"], "limit")

    def test_json_unicode_and_structure_contract(self):
        text = r'{"🙂":[true,0,null],"greeting":"\ud83d\ude42"}'
        self.assertEqual(w.json_pointer(text, "/greeting")["value"], "🙂")
        report = w.json_structure(text)
        self.assertEqual((report["root"], report["keys"], report["max_depth"]),
                         ("object", ["greeting", "🙂"], 2))
        self.assertEqual(report["types"], {"object":1, "array":1, "boolean":1, "number":1, "null":1, "string":1})
        for malformed in (r'{"name":"\ud800"}', r'{"\udfff":0}'):
            self.assertEqual(w.json_pointer(malformed, "")["reason"], "bad_arg")
        self.assertEqual(w.json_structure('{"x":[' + ",".join(["0"]*4094) + ']}')["ok"], True)
        self.assertEqual(w.json_structure('{"x":[' + ",".join(["0"]*4095) + ']}')["reason"], "limit")

    def test_clean_error_for_non_utf8_and_validate_before_open(self):
        (self.root / "bad.txt").write_bytes(b"\xffplain")
        error = w.workspace_excerpt("bad.txt")
        self.assertEqual(error["reason"], "denied")
        self.assertNotIn("plain", str(error))
        with patch.object(w, "_document", side_effect=AssertionError("not a file operation")):
            self.assertEqual(w.workspace_compare("a.md", "b.md", 8)["reason"], "bad_arg")

    def test_files_are_read_only(self):
        source = (self.root / "example.md").read_bytes()
        self.assertTrue(w.workspace_compare("example.md", "other.md")["ok"])
        self.assertEqual((self.root / "example.md").read_bytes(), source)
        self.assertEqual(sorted(f.name for f in self.root.iterdir()), ["example.md", "other.md"])

    def test_file_boundaries(self):
        for p in (
            "/etc/passwd",
            "C:/Users/foo.txt",
            r"D:\x.txt",
            "../other.md",
            "dir/../x.md",
            "//remote/share.txt",
            "foo:bar.txt",
            ".git/config",
            ".env",
            "id_rsa",
            "credentials.json",
            "browser/cookies.txt",
            "chrome/note.txt",
            "NUL.txt",
            "doc.bin",
            "doc.md.",
            "hello . /x.txt",
            "a/./b.md",
            "a\\b.md",
        ):
            with self.subTest(path=p):
                self.assertFalse(w.workspace_excerpt(p)["ok"])
        for n, s in (
            ("x.md", "Authorization: Bearer abcdefghijklmnop"),
            ("measure.txt", "password = danger"),
            ("notes.md", "-----BEGIN OPENSSH PRIVATE KEY-----"),
        ):
            (self.root / n).write_text(s, encoding="utf-8")
            res = w.workspace_excerpt(n)
            self.assertFalse(res["ok"])
            self.assertNotIn(s, json.dumps(res))
        (self.root / "large.txt").write_bytes(b"0" * 65537)
        self.assertEqual(w.workspace_format("large.txt")["reason"], "limit")
        (self.root / "binary.txt").write_bytes(b"bad\0record")
        self.assertEqual(w.workspace_excerpt("binary.txt")["reason"], "denied")

    def test_chunk_roundtrip(self):
        original = ("абв " * 47 + "\n\n") * 7
        chunks = []
        offset = 0
        while offset is not None:
            result = w.text_chunk(original, offset, 90)
            self.assertTrue(result["ok"])
            self.assertTrue(0 < len(result["text"]) <= 90)
            chunks.append(result["text"])
            offset = result["next_offset"]
        self.assertEqual("".join(chunks), original)

    def test_workspace_selection(self):
        os.environ.pop(w.WORKSPACE_ENV)
        self.assertEqual(w.workspace_excerpt("example.md")["reason"], "workspace_unset")
        for bad in (Path.home(), Path(Path.home().anchor), "relative"):
            os.environ[w.WORKSPACE_ENV] = str(bad)
            self.assertFalse(w.workspace_excerpt("example.md")["ok"])
        os.environ[w.WORKSPACE_ENV] = str(self.root)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "é.md").write_text("Hé\n", encoding="utf-8")
        self.assertEqual(w.workspace_excerpt("docs/é.md")["text"], "Hé")

    @unittest.skipIf(os.name == "nt", "Needs POSIX link permissions")
    def test_links_and_special_files(self):
        other = Path(self.temp.name) / "elsewhere"
        other.mkdir()
        note = other / "public.txt"
        note.write_text("external", encoding="utf-8")
        (self.root / "link.md").symlink_to(note)
        (self.root / "linkdir").symlink_to(other, target_is_directory=True)
        os.link(note, self.root / "hard.md")
        os.mkfifo(self.root / "pipe.md")
        for p in ("link.md", "linkdir/public.txt", "hard.md", "pipe.md"):
            with self.subTest(path=p):
                res = w.workspace_excerpt(p)
                self.assertFalse(res["ok"])
                self.assertNotIn("external", repr(res))

    def test_sensitive_app_state_never_read(self):
        private = self.root / "application-state"
        private.mkdir()
        (private / "data.json").write_text('{"allow":true}', encoding="utf-8")
        os.environ["AIPC_HOME"] = str(private)
        self.assertFalse(w.workspace_excerpt("application-state/data.json")["ok"])

    def test_format_newline_and_output_identity(self):
        (self.root / "a.txt").write_text("same", encoding="utf-8")
        (self.root / "b.txt").write_bytes(b"same\n")
        diff = w.workspace_compare("a.txt", "b.txt")
        self.assertFalse(diff["equal"])
        self.assertIn("No newline at end of file", diff["text"])
        self.assertTrue(w.workspace_compare("a.txt", "a.txt")["equal"])
        self.assertAlmostEqual(w.unit_convert(32, "F", "C")["value"], 0, places=10)


def test_workspace_profile_stdio_end_to_end(tmp_path, request):
    """The same CLI/stdio route used by an IDE; only generated local fixtures."""
    import asyncio
    import sys
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    # Default temp directories on Windows and macOS can be protected.
    # A disposable checkout-local directory is the intended workspace scope.
    temp = tempfile.TemporaryDirectory(prefix="aipc-workspace-test-",
            dir=Path(__file__).resolve().parents[1])
    request.addfinalizer(temp.cleanup)
    base = Path(temp.name)
    root = base / "demo"
    root.mkdir()
    (root / "note.md").write_text("one\nمرحبا\n", encoding="utf-8")
    async def verify():
        params = StdioServerParameters(command=sys.executable,
                    args=["-m", "aipc", "mcp", "--profile", "workspace"],
                    env={**os.environ, "AIPC_WORKSPACE_DIR": str(root)},
                    cwd=str(Path(__file__).resolve().parents[1]))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                assert {"workspace_excerpt", "json_structure", "python_complexity"} <= tools
                assert "run_cmd" not in tools
                async def call(name, kwargs, *, expect_error=False):
                    out = await session.call_tool(name, kwargs)
                    assert out.isError == expect_error
                    return json.loads(out.content[0].text)
                assert (await call("workspace_excerpt", {"path":"note.md", "first_line":2}))["text"] == "مرحبا"
                assert not (await call("workspace_excerpt", {"path":"other.bin"}, expect_error=True))["ok"]
                profile = await call("json_structure", {"json_text":'{"p":[0,1]}'})
                assert profile["types"]["number"] == 2 and profile["untrusted"]
                rows = await call("table_select", {"csv_text":"\ufeffa,b\n1,2", "columns":["b"]})
                assert rows["rows"] == [["2"]]
                score = await call("python_complexity", {"source":"def a():\n def b():\n  if 1: return 1\n"})
                assert [(x["name"],x["branch_score"]) for x in score["items"]] == [("b",2),("a",1)]
    asyncio.run(asyncio.wait_for(verify(), timeout=30))


if __name__ == "__main__":
    unittest.main()

def test_identical_json_still_fully_validates_and_distinguishes_boolean_from_number():
    for s in ('{"x":1,"x":1}', '["\\udfff"]', '[[[[', "[1e99999]", "["*34+"0"+"]"*34):
        assert not w.json_changes(s,s)["ok"]
    assert not w.json_changes("null","null", limit=True)["ok"]
    assert w.json_changes('{"x":[1]}','{"x":[true]}')["changes"] == [
        {"path": "/x/0", "op": "replace"}]


def test_unicode_whitespace_counts_all_but_caps_line_lists():
    rows=["ab "+"\t", "ok", "\u00a0\u200b", "s\u2060", "f\ufeff", "\u00ad"]*100
    s="\n".join(rows)
    got=w.text_whitespace_audit(s)
    for name,pred in (("trailing", lambda x:x!=x.rstrip(" \t")),
                     ("nbsp", lambda x:"\u00a0" in x),
                     ("invisible_format",lambda x:any(c in "\u200b\u2060\ufeff\u00ad" for c in x))):
        hits=[i for i,line in enumerate(rows,1) if pred(line)]
        assert got[name] == {"count":len(hits), "lines":hits[:32]}
    for x in (True, None, "NaN", "inf", float("-inf"), "1e101", float("nan")):
        assert not w.weighted_average([1,x],[1,1])["ok"]
