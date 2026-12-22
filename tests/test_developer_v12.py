from aipc import developer_v12 as d

def test_developer_pack():
    src="import os\nimport os\nclass A:\n    def f(self, a:int)->int:\n        if a: return a\n        return 0\n"
    assert d.python_syntax(src)["valid"]
    assert d.python_definitions(src)["count"] == 1
    assert d.python_classes(src)["items"][0]["methods"] == ["f"]
    assert d.python_imports(src)["count"] == 2
    assert d.python_complexity(src)["items"][0]["branch_score"] == 2
    assert d.python_documentation_coverage(src)["documented"] == 0
    assert d.python_duplicate_imports(src)["count"] == 1
    assert d.python_token_summary(src)["ok"]
    assert d.python_type_hint_coverage(src)["annotated_parameters"] == 1
    assert d.python_exception_summary("try: pass\nexcept: pass")["items"][0]["bare"]
    assert d.python_control_flow_inventory(src)["counts"]["Return"] == 2

def test_document_pack():
    assert d.markdown_heading_jumps("# A\n### B")["jumps"][0]["line"] == 2
    assert d.markdown_fence_summary("```py\nx=1\n```")["blocks"] == 1
    assert d.html_tag_inventory("<p>Hello</p>")["tags"] == {"p":1}
    assert d.html_accessibility_summary("<img src='x'>")["images_without_alt"] == 1
    assert d.xml_validate("<root/>")["valid"]
    assert not d.xml_validate("<!DOCTYPE root><root/>")["valid"]
    assert d.xml_structure("<root><a/></root>")["max_depth"] == 2
    assert d.toml_validate("a=1")["valid"]
    assert d.text_unicode_summary("é🙂")["bytes_utf8"] == 6
    assert d.text_indentation_summary(" \tfoo")["mixed_lines"] == [1]
    assert d.text_line_ending_summary("a\r\nb\n")["crlf"] == 1
    assert d.text_overlong_lines("a"*110)["count"] == 1

def test_bounded_and_no_execution():
    assert not d.python_syntax("x"*100001)["ok"]
    assert d.python_syntax("raise RuntimeError('never executed')")["valid"]
    assert not d.python_syntax("def")["valid"]
    assert not d.xml_validate("<root>")["valid"]


def test_complexity_scopes_and_variadic_arguments():
    src = ("def outer(a=1):\n"
           "    def inner(x, /, *args: int, config=None, **kw: str):\n"
           "        return 2 if x else 1\n"
           "    class A:\n"
           "        def f(self):\n"
           "            if 1: return 1\n"
           "    return lambda x: 1 if x else 2\n")
    assert {r["name"]: r["branch_score"] for r in d.python_complexity(src)["items"]} == {
        "outer": 1, "inner": 2, "f": 2}
    definitions = {r["name"]: r["args"] for r in d.python_definitions(src)["items"]}
    assert definitions == {"outer":1, "inner":4, "f":1}
    hints = d.python_type_hint_coverage(src)
    assert (hints["parameters"], hints["annotated_parameters"]) == (5, 2)


def test_markdown_scans_past_the_display_cap_and_only_closes_real_fences():
    many = "# ok\n"*137 + "  ### skipped\n"
    result = d.markdown_heading_jumps(many)
    assert result == {"ok": True, "jumps": [{"line":138, "previous":1, "level":3}],
                      "checked_headings":138, "truncated":False}
    text = "  ```py\n# hidden\n```not_a_close\n### still hidden\n```\n# one\n    ```\n#### four"
    assert d.markdown_fence_summary(text) == {"ok":True,"blocks":1,"languages":{"py":1},"unclosed":False}
    assert d.markdown_heading_jumps(text)["jumps"] == [{"line":8,"previous":1,"level":4}]
    assert d.markdown_fence_summary("~~~~\n~~~\n")["unclosed"]
    assert d.markdown_fence_summary("~~~\n~~~~  \n")["unclosed"] is False
    langs = d.markdown_fence_summary("".join(f"~~~lang{i}\n~~~\n" for i in range(127)))
    assert (langs["blocks"], len(langs["languages"]), langs["other_blocks"]) == (127, 100, 27)


def test_bounded_reports_clean_unicode_and_across_tools():
    import inspect
    for fn in d.TOOLS:
        assert fn(inspect.Parameter.empty)["ok"] is False
        assert not fn("\ud800")["ok"]
    assert inspect.signature(d.text_overlong_lines).parameters["width"].default == 100
    assert d.text_overlong_lines("ok", None)["reason"] == "invalid_input"
    assert d.python_definitions("def " + "x"*17000 + "(): pass")["reason"] == "output_limit"
    xml = d.xml_validate("<a>\n</b>")
    assert xml["line"] == 2 and xml["column"] >= 1 and not xml["valid"]

def test_statement_inventory_matches_full_ast_walk_across_nested_scopes():
    import ast
    from aipc import developer_v12 as d
    src = ("class Box:\n"
           "    async def work(self, x):\n"
           "        async with x:\n"
           "            try:\n"
           "                for t in x:\n"
           "                    if t: import sys\n"
           "                else: import math\n"
           "            except ValueError:\n"
           "                import json\n"
           "            else: import io\n"
           "            finally: import types\n"
           "        match x:\n"
           "            case 4:\n"
           "                def nested(): return [q for q in x if q]\n"
           "            case _:\n"
           "                class Last: pass\n")
    root = ast.parse(src)
    types = (ast.stmt, ast.Module, ast.ExceptHandler, ast.match_case)
    assert list(d._statements(root)) == [n for n in ast.walk(root) if isinstance(n, types)]


def test_unicode_summary_distribution_matches_codepoint_oracle():
    import collections
    import unicodedata as u
    from aipc import developer_v12 as d
    for s in ("", "Hello" * 2000, ("A\u0301\u200b\U0001f600\u8a9e" * 1200),
              "a"*300 + "".join(chr(i) for i in range(0x4000, 0x6100))):
        ref = collections.Counter(map(u.category, s))
        got = d.text_unicode_summary(s)
        assert list(got["categories"].items()) == list(ref.items())
        assert got["combining"] == sum(bool(u.combining(c)) for c in s)
        assert got["bytes_utf8"] == len(s.encode("utf-8"))
