"""Contract tests on a simulated foreground Win32/UIA provider. No desktop access."""
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from aipc import semantic_v12 as ui


class Control:
    def __init__(self, kind, key, label="", children=(), hidden=False, secret=False,
                 enabled=True, focused=False, pid=7, rect=(10, 10, 400, 200)):
        self._label, self.reads, self.child_reads = label, 0, 0
        self.ControlTypeName = kind + "Control"
        self.Element = SimpleNamespace(GetRuntimeId=lambda: (1, key))
        self.NativeWindowHandle = 42
        self.IsOffscreen, self.IsPassword, self.ProcessId = hidden, secret, pid
        self.IsEnabled, self.HasKeyboardFocus = enabled, focused
        self.BoundingRectangle = SimpleNamespace(**dict(zip(("left", "top", "right", "bottom"), rect)))
        self.children, self.sibling = children, None
        for a, b in zip(children, children[1:]):
            a.sibling = b

    @property
    def Name(self):
        self.reads += 1
        return self._label

    def GetFirstChildControl(self):
        self.child_reads += 1
        return self.children[0] if self.children else None

    def GetNextSiblingControl(self):
        return self.sibling


class SemanticTests(unittest.TestCase):
    def setUp(self):
        ui.clear_semantic_cache()
        self.target = (42, 7)
        self.root = Control("Window", 1, children=[
            Control("ToolBar", 2, children=[
                Control("Button", 3, "Save", focused=True),
                Control("Button", 4, "Export", enabled=False)
            ])
        ])
        self.addCleanup(ui.clear_semantic_cache)
        self.active = patch.object(ui, "_active", side_effect=lambda: self.target)
        self.active.start()
        self.addCleanup(self.active.stop)
        self.capture = patch.object(ui, "_capture", side_effect=lambda t, cap: ui._walk(self.root, t, cap))
        self.capture_call = self.capture.start()
        self.addCleanup(self.capture.stop)

    def test_complete_read_flow_without_recapture(self):
        op = ui.semantic_open()
        self.assertTrue(op["ok"])
        self.assertEqual(len(op["snapshot"]), 24)
        h = op["snapshot"]
        summary = ui.semantic_summary(h)
        self.assertEqual(summary["roles"], {"button": 2, "toolbar": 1, "window": 1})
        self.assertTrue(summary["untrusted"])
        self.assertEqual(summary["disabled"], 1)
        self.assertEqual(ui.semantic_page(h, limit=1)["next"], 1)
        self.assertEqual(ui.semantic_page(h, start=3)["rows"], [[4, 2, "button", "Export", "d"]])
        self.assertEqual(ui.semantic_find(h, "sAvE", "button")["rows"], [[3, 2, "button", "Save", "f"]])
        self.assertEqual(ui.semantic_find(h, text=".*")["rows"], [])
        self.assertFalse(ui.semantic_node(h, 4)["enabled"])
        self.assertEqual([r[0] for r in ui.semantic_children(h, 2)["rows"]], [3, 4])
        self.assertEqual([r[0] for r in ui.semantic_path(h, 3)["rows"]], [1, 2, 3])
        self.assertEqual(ui.semantic_focus(h)["row"][3], "Save")
        self.assertEqual(self.capture_call.call_count, 1)
        self.assertTrue(ui.semantic_forget(h)["ok"])
        self.assertFalse(ui.semantic_page(h)["ok"])

    def test_no_read_for_hidden_protected_unknown_or_input(self):
        bad_controls = [
            Control("Button", 3, "hidden", hidden=True),
            Control("Button", 4, "protected", secret=True),
            Control("Edit", 5, "field value"),
            Control("ComboBox", 6, "editable value"),
            Control("Text", 7, "unsolicited document text"),
            Control("Button", 8, "wrong process", pid=72),
            Control("Window", 9, "other window"),
            Control("Button", 10, "outside", rect=(500, 300, 600, 400)),
        ]
        for c in bad_controls:
            c.children = [Control("Button", 11, "must_not_read")]
        self.root = Control("Window", 1, "No document or window title", children=bad_controls)
        handle = ui.semantic_open()["snapshot"]
        rows = ui.semantic_page(handle)["rows"]
        self.assertEqual([r[2] for r in rows], ["window", "input", "combo"])
        self.assertTrue(all(not r[3] for r in rows))
        self.assertEqual(self.root.reads, 0)
        self.assertTrue(all(c.reads == c.child_reads == c.children[0].reads == 0 for c in bad_controls))

    def test_missing_visibility_and_secrecy_fail_closed(self):
        b1, b2 = Control("Button", 2, "red"), Control("Button", 3, "blue")
        del b1.IsPassword
        del b2.IsOffscreen
        self.root = Control("Window", 1, children=[b1, b2])
        opened = ui.semantic_open()
        self.assertEqual(opened["count"], 1)
        self.assertTrue(opened["partial"])
        self.assertEqual((b1.reads, b2.reads), (0, 0))
        self.root.NativeWindowHandle = 91
        self.assertEqual(ui.semantic_open()["reason"], "foreground_unavailable")

    def test_visible_label_privacy_and_unicode_search(self):
        self.root = Control("Window", 1, children=[
            Control("Button", 2, "examp\u200ble@invalid.test"),
            Control("Button", 3, "Test Token " + "x" * 36),
            Control("Button", 4, "  ＳＰＥＩＣＨＥＲＮ  "),
            Control("Button", 5, "Пароль приложения"),
            Control("Button", 6, "选项"),
        ])
        h = ui.semantic_open()["snapshot"]
        self.assertEqual([r[3] for r in ui.semantic_page(h)["rows"]],
                         ["", "", "", "SPEICHERN", "", "选项"])
        self.assertEqual(ui.semantic_find(h, "speichern")["total"], 1)

    def test_invalid_args_and_resource_limits(self):
        self.assertFalse(ui.semantic_open(max_nodes=True)["ok"])
        h = ui.semantic_open(2)["snapshot"]
        self.assertTrue(ui.semantic_summary(h)["partial"])
        for bad in (-1, 0, 257, 3.2, "10"):
            self.assertFalse(ui.semantic_open(bad)["ok"])
        for bad in (-1, True, 0, "button", 42):
            self.assertFalse(ui.semantic_node(h, bad)["ok"])
        for kw in ({"start": True}, {"limit": -2}, {"budget_bytes": 1}):
            self.assertFalse(ui.semantic_page(h, **kw)["ok"])
        for kw in ({}, {"text": "a" * 65}, {"role": "B**"}, {"text": ["tab"]}):
            self.assertFalse(ui.semantic_find(h, **kw)["ok"])
        hidden = [Control("Button", i, hidden=True) for i in range(600)]
        self.root = Control("Window", 1, children=hidden)
        self.assertTrue(ui.semantic_open()["partial"])
        deep = Control("Button", 60, "deep")
        for i in range(50):
            deep = Control("Pane", i, children=[deep])
        self.root = Control("Window", 0, children=[deep])
        self.assertTrue(ui.semantic_open()["partial"])

    def test_expiry_eviction_focus_change_and_error_sanitization(self):
        handles = [ui.semantic_open()["snapshot"] for _ in range(5)]
        self.assertFalse(ui.semantic_page(handles[0])["ok"])
        with patch.object(ui.time, "monotonic", return_value=sys.float_info.max):
            self.assertFalse(ui.semantic_find(handles[-1], "Save")["ok"])
        h = ui.semantic_open()["snapshot"]
        self.target = (43, 7)
        self.assertEqual(ui.semantic_summary(h), {"ok": False, "reason": "foreground_changed"})
        self.capture_call.side_effect = ValueError("private window name here")
        self.assertEqual(ui.semantic_open(), {"ok": False, "reason": "foreground_unavailable"})

    def test_change_during_capture_is_discarded(self):
        with patch.object(ui, "_active", side_effect=[(42, 7), (42, 7), (43, 8)]):
            self.assertEqual(ui.semantic_open()["reason"], "foreground_changed")
        self.assertEqual(len(ui._cache), 0)

    def test_diff_is_not_a_positional_zip(self):
        b = ui.semantic_open()["snapshot"]
        self.root = Control("Window", 1, children=[Control("ToolBar", 2, children=[
            Control("Button", 5, "New"), Control("Button", 3, "Save", enabled=False)])])
        a = ui.semantic_open()["snapshot"]
        d = ui.semantic_diff(b, a)
        self.assertEqual(d["matched"], 3)
        self.assertEqual(d["rows"], [["-", 4, 0], ["+", 0, 3], ["~", 3, 4]])
        self.assertEqual(ui.semantic_diff(a, a)["rows"], [])

    def test_missing_or_duplicate_runtime_ids_not_matched(self):
        self.root = Control("Window", 1, children=[Control("Button", 2, "A"), Control("Button", 2, "B")])
        self.root.Element = None
        b, a = ui.semantic_open()["snapshot"], ui.semantic_open()["snapshot"]
        d = ui.semantic_diff(b, a)
        self.assertEqual(d["matched"], 0)
        self.assertEqual(d["total"], 6)
        self.assertEqual({row[0] for row in d["rows"]}, {"?"})
        self.assertEqual(ui.semantic_diff(a, a)["rows"], [])

    def test_page_unicode_wire_budget_and_complete_cursor(self):
        self.root = Control("Window", 1, children=[Control("Button", i, "日" * 63)
                                                 for i in range(2, 90)])
        h = ui.semantic_open()["snapshot"]
        ids, start = [], 0
        while start is not None:
            res = ui.semantic_page(h, start=start, limit=100, budget_bytes=512)
            self.assertLessEqual(ui._bytes(res), 512)
            self.assertTrue(res["rows"])
            ids += [r[0] for r in res["rows"]]
            start = res["next"]
        self.assertEqual(ids, list(range(1, 90)))

    def test_incremental_budget_matches_full_serialization_oracle(self):
        # Independent oracle: charge the *complete* response after every append.
        # Include cursor digit boundaries, UTF-8/escaping, offsets and tight budgets.
        templates = ('x', '中' * 63, '"quote"', 'a\\b', '🧭' * 61, 'line\nfeed')
        nodes = [ui._Node(i + 1, 0, "button", templates[i % len(templates)], "", None)
                 for i in range(107)]
        def oracle(start, limit, budget):
            result = ui._good(total=len(nodes), rows=[], next=None, partial=True)
            for i in range(start, min(len(nodes), start + limit)):
                result["rows"].append(nodes[i].row())
                result["next"] = i + 1 if i + 1 < len(nodes) else None
                if ui._bytes(result) > budget:
                    result["rows"].pop()
                    result["next"] = i
                    break
            return result
        for start in (0, 9, 10, 70, 99, 100, 106, 107, 108):
            for budget in (512, 513, 620, 1024, 1791, 2048, 4095, 8192):
                for limit in (1, 16, 100):
                    actual = ui._page(nodes, start, limit, budget, partial=True)
                    self.assertEqual(actual, oracle(start, limit, budget))
                    self.assertLessEqual(ui._bytes(actual), budget)

    def test_cached_reads_stay_isolated_and_fail_closed_on_focus_change(self):
        h = ui.semantic_open()["snapshot"]
        ui.semantic_summary(h)["roles"]["button"] = 0
        ui.semantic_page(h)["rows"][2][3] = "changed by caller"
        self.assertEqual(ui.semantic_summary(h)["roles"]["button"], 2)
        self.assertEqual(ui.semantic_find(h, "Save")["rows"][0][3], "Save")
        self.target = (98, 91)
        self.assertEqual(ui.semantic_summary(h)["reason"], "foreground_changed")
        self.target = (42, 7)
        self.assertEqual(ui.semantic_page(h)["reason"], "invalid_or_expired_snapshot")
        self.assertEqual(self.capture_call.call_count, 1)

    def test_open_preview_eliminates_followup_without_weakening_redaction(self):
        protected = Control("Button", 8, "Hidden pass", secret=True)
        self.root = Control("Window", 1, children=[Control("Button", 2, "OK"), protected])
        for bad in (True, -1, 17, "3"):
            self.assertEqual(ui.semantic_open(preview_rows=bad), {"ok":False,"reason":"invalid_preview_rows"})
        self.assertEqual(self.capture_call.call_count, 0)
        opened = ui.semantic_open(preview_rows=1)
        p = ui.semantic_page(opened["snapshot"], limit=1)
        self.assertEqual(opened["rows"], p["rows"])
        self.assertEqual(opened["next"], 1)
        self.assertEqual(ui.semantic_page(opened["snapshot"], start=opened["next"])["rows"],
                         [[2, 1, "button", "OK", ""]])
        self.assertEqual(protected.reads, 0)
        plain=ui.semantic_open()
        self.assertNotIn("rows", plain)
        self.assertNotIn("next", plain)

    def test_observed_focus_loss_invalidates_all_related_handles_and_deltas(self):
        a,b = ui.semantic_open()["snapshot"], ui.semantic_open()["snapshot"]
        ui.semantic_diff(a,b)
        self.assertTrue(ui._changes)
        self.target=(13,9)
        self.assertEqual(ui.semantic_focus(b)["reason"],"foreground_changed")
        self.target=(42,7)
        self.assertEqual(ui.semantic_page(a)["reason"],"invalid_or_expired_snapshot")
        self.assertFalse(ui._changes)

    def test_forgotten_while_building_reply_releases_no_rows(self):
        handle = ui.semantic_open()["snapshot"]
        original = ui._page

        def revoked(*args, **kwargs):
            result = original(*args, **kwargs)
            self.assertTrue(result["rows"])
            self.assertTrue(ui.semantic_forget(handle)["ok"])
            return result

        with patch.object(ui, "_page", side_effect=revoked):
            self.assertEqual(ui.semantic_page(handle),
                             {"ok": False, "reason": "invalid_or_expired_snapshot"})

    def test_page_boundaries_full_chunk_and_escaped_utf8(self):
        # Force the fast path (>=8 rows). Neither huge Unicode labels nor JSON
        # escapes are free. All cursor lengths and bytes equal a full dump.
        labels = ("a", "quote\"slash\\", "\x00\x1e", "\u591a\U0001f600")
        nodes = [ui._Node(i+1, 0, "button", labels[i % 4] * 5, "df", None) for i in range(108)]
        self.assertTrue(all(n.wire_size == ui._bytes(n.row()) for n in nodes))
        for start in (0, 7, 91, 99):
            for limit in (8, 16, 100):
                end = min(start + limit, len(nodes))
                envelope = ui._good(total=len(nodes), rows=[n.row() for n in nodes[start:end]],
                                    next=end if end < len(nodes) else None, partial=False)
                exact = ui._bytes(envelope)
                for budget in (max(512, exact - 1), max(512, exact), 8192):
                    answer = ui._page(nodes, start, limit, budget, partial=False)
                    self.assertLessEqual(ui._bytes(answer), budget)
                    if exact <= budget:
                        self.assertEqual(answer, envelope)
                    else:
                        self.assertEqual(answer["next"], end - 1)

    def test_partial_diff_never_claims_unobserved_additions_and_deletions(self):
        a=ui.semantic_open(2)["snapshot"]
        b=ui.semantic_open()["snapshot"]
        self.assertEqual(ui.semantic_diff(a,b)["rows"], [["?",0,3],["?",0,4]])
        self.assertEqual(ui.semantic_diff(b,a)["rows"], [["?",3,0],["?",4,0]])
        # Invalid pagination does not do the comparison.
        with patch.object(ui,"_compute_changes") as call:
            self.assertFalse(ui.semantic_diff(a,b,start=-1)["ok"])
            call.assert_not_called()

    def test_unknown_parent_identity_is_not_silently_matched(self):
        self.root.children[0].Element=None
        a,b=ui.semantic_open()["snapshot"],ui.semantic_open()["snapshot"]
        rows=ui.semantic_diff(a,b)["rows"]
        self.assertIn(["?",3,3],rows)
        self.assertIn(["?",4,4],rows)

    def test_diff_cache_fresh_rows_expiry_and_foreground_checks(self):
        b=ui.semantic_open()["snapshot"]
        self.root.children[0].children[0]._label="OK"
        a=ui.semantic_open()["snapshot"]
        with patch.object(ui,"_compute_changes", wraps=ui._compute_changes) as count:
            ui.semantic_diff(b,a)["rows"][0][0]="corrupted"
            self.assertEqual(ui.semantic_diff(b,a)["rows"], [["~",3,3]])
            self.assertEqual(count.call_count,1)
        self.assertEqual(ui._Change("?",21,220).wire_size,ui._bytes(["?",21,220]))
        self.assertFalse(any(isinstance(v,ui._Node) for entry in ui._changes.values() for v in entry[1]))
        self.assertTrue(ui.semantic_forget(b)["ok"])
        self.assertFalse(ui._changes)
        with patch.object(ui.time,"monotonic",return_value=sys.float_info.max):
            self.assertFalse(ui.semantic_page(a)["ok"])

    def test_busy_or_cleared_observation_never_opens_or_leaks_another_handle(self):
        with ui._capture_gate:
            self.assertEqual(ui.semantic_open(preview_rows=2),{"ok":False,"reason":"capture_in_progress"})
        self.assertEqual(self.capture_call.call_count,0)
        self.capture_call.side_effect=lambda t,cap: (ui.clear_semantic_cache(),ui._walk(self.root,t,cap))[1]
        self.assertEqual(ui.semantic_open(preview_rows=2),{"ok":False,"reason":"observation_cleared"})
        self.assertFalse(ui._cache)

    def test_repeated_sibling_wrapper_stops_without_duplicate_reads(self):
        a,b=self.root.children[0].children
        b.sibling=a
        r=ui.semantic_open(preview_rows=16)
        self.assertTrue(r["partial"])
        self.assertEqual(len(r["rows"]),4)
        self.assertEqual((a.reads,b.reads),(1,1))

    def test_guarded_fastmcp_compact_profile_preview_obeys_explicit_consent(self):
        import asyncio, os, tempfile
        from aipc import server
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"AIPC_HOME":home}):
            async def check():
                srv=server.create_server("compact")
                listed={tool.name:tool for tool in await srv.list_tools()}
                self.assertIn("preview_rows",listed["semantic_open"].inputSchema["properties"])
                with patch("aipc.notify.confirm_action",side_effect=["deny","once"]) as confirm:
                    denied_result=await srv.call_tool("semantic_open",{"preview_rows":2})
                    self.assertTrue(denied_result.isError)
                    denied=denied_result.structuredContent
                    self.assertFalse(denied["ok"])
                    self.assertEqual(self.capture_call.call_count,0)
                    opened=json.loads((await srv.call_tool("semantic_open",{"preview_rows":2}))[0].text)
                    self.assertTrue(opened["ok"], opened)
                    self.assertEqual(confirm.call_count,2)
                    self.assertEqual(opened["source"],"semantic")
                    self.assertEqual(len(opened["rows"]),2)
                    more=json.loads((await srv.call_tool("semantic_page",{"snapshot":opened["snapshot"], "start":opened["next"]}))[0].text)
                    self.assertEqual(more["rows"][0],[3,2,"button","Save","f"])
                    self.assertEqual(self.capture_call.call_count,1)
            asyncio.run(check())

    def test_registered_tools_all_typed(self):
        import inspect
        self.assertEqual(len({t.__name__ for t in ui.SEMANTIC_TOOLS}), 10)
        for t in ui.SEMANTIC_TOOLS:
            self.assertTrue(t.__doc__)
            sig = inspect.signature(t)
            self.assertNotEqual(sig.return_annotation, inspect.Signature.empty)
            self.assertTrue(all(v.annotation != inspect.Parameter.empty for v in sig.parameters.values()))

    def test_non_windows_fails_closed(self):
        self.active.stop()
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(ui.semantic_open(), {"ok": False, "reason": "windows_uia_required"})

    def test_win32_target_checks_before_uia(self):
        self.active.stop()
        fake = Mock()
        fake.GetForegroundWindow.return_value = 42
        fake.IsWindowVisible.return_value = 1
        fake.IsIconic.return_value = 0

        def winclass(name):
            def read(_hwnd, buf, _size):
                buf.value = name
                return len(name)
            return read

        def identify(_hwnd, ptr):
            ptr._obj.value = 7
            return 917

        fake.GetWindowThreadProcessId.side_effect = identify
        with patch.object(ui.sys, "platform", "win32"), patch.object(
                ui.ctypes, "windll", SimpleNamespace(user32=fake), create=True):
            fake.GetClassNameW.side_effect = winclass("app")
            self.assertEqual(ui._active(), (42, 7))
            for classname in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                fake.GetClassNameW.side_effect = winclass(classname)
                self.assertEqual(ui.semantic_open()["reason"], "desktop_out_of_scope")
            fake.IsIconic.return_value = 1
            self.assertEqual(ui.semantic_open()["reason"], "no_visible_foreground")

    def test_synthetic_compact_wire_benchmark(self):
        # Equal fields in both encodings, including ID/parent/flags. No tokenizer
        # dependency; compare exact UTF-8 bytes, not claims about provider billing.
        self.root = Control("Window", 1, children=[
            Control("Button", i, "Action " + str(i)) for i in range(2, 65)])
        h = ui.semantic_open()["snapshot"]
        p = ui.semantic_page(h, limit=100, budget_bytes=8192)
        verbose = {"ok": True, "untrusted": True, "count": len(p["rows"]), "nodes": [
            {"id": i, "parent": parent, "role": role, "accessible_label": label,
             "is_enabled": "d" not in flags, "has_keyboard_focus": "f" in flags}
            for i, parent, role, label, flags in p["rows"]]}
        second = ui.semantic_open()["snapshot"]  # Independent unchanged observation.
        sizes = tuple(ui._bytes(o) for o in (verbose, p, ui.semantic_summary(h), ui.semantic_diff(h, second)))
        self.assertLess(sizes[1], sizes[0] * .6)
        self.assertLess(sizes[2], sizes[1] * .2)
        self.assertLess(sizes[3], 160)
        print(f"semantic 64-node synthetic UTF-8 bytes verbose/page/summary/unchanged_diff: {sizes}")


if __name__ == "__main__":
    unittest.main()
