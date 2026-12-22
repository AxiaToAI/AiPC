"""Сверка tools.json с сервером и README: число и имена инструментов.

Использование:
  python tools/gen_tools_table.py --check      # проверки для CI
  python tools/gen_tools_table.py --gen-table  # markdown-таблица групп в stdout
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass  # под pytest/capture нечего перенастраивать

ROOT = Path(__file__).resolve().parent.parent

# Группы README: имя -> ожидаемые tools (проверяем покрытие всех 70).
GROUPS_EN = {
    "Vision": ["screen_see", "screen_region", "screen_burst", "window_shot",
               "pixel_color", "ui_snapshot", "ui_find", "assert_ui",
               "windows_list", "window_focus", "window_manage", "window_find",
               "get_active_window", "wait_for_window", "wait_for_ui_element",
               "wait_for_change", "screenshot_diff", "screen_info"],
    "Mouse & keyboard": ["mouse_move", "mouse_click", "mouse_drag",
                         "mouse_double_click", "mouse_right_click",
                         "mouse_middle_click", "mouse_position", "scroll",
                         "type_text", "press_key", "key_down", "key_up",
                         "clipboard_set", "clipboard_get", "clipboard_set_image",
                         "clipboard_get_image", "sleep", "open_app", "focus_type"],
    "Browser": ["browser_tabs", "browser_goto", "browser_eval",
                "browser_active_tab", "browser_close_tab", "browser_history_search"],
    "Files & system": ["fs_list", "fs_read", "fs_write", "fs_find", "fs_stat",
                       "fs_mkdir", "fs_delete", "fs_move", "run_cmd",
                       "process_list", "process_find", "wait_for_process",
                       "download_file"],
    "Network & machine": ["web_search_pc", "ssh_exec", "ssh_sftp_get",
                          "ssh_sftp_put", "sys_info", "net_check", "env_get"],
    "Human & debug": ["notify_user", "ask_user", "aipc_status", "logs_tail"],
    "Audio": ["audio_listen"],
    "Video": ["video_info", "video_frames"],
}



def catalog():
    """Use actual MCP schemas, not a regex that misses dynamically registered tools."""
    sys.path.insert(0,str(ROOT))
    from aipc import server as S, policy as P, panic
    S._prewarm_done=True
    panic.start_watcher=lambda:None
    server=S.create_server("full")
    groups={name:g for g,items in GROUPS_EN.items() for name in items}
    groups.update({name:group.capitalize() for name,(_,group,_,_) in S._extension_registry().items()})
    groups.update({name:"Catalog" for name in S.CATALOG_NAMES})
    result=[]
    for t in sorted(server._tool_manager.list_tools(),key=lambda x:x.name):
        params=t.parameters or {}
        result.append({"name":t.name,"args":list(params.get("properties",{})),
            "category":groups[t.name],"risk":P.risk_of(t.name),
            "description":str(t.description or "").splitlines()[0] if t.description else ""})
    return result

def main():
    rows=catalog()
    rendered=json.dumps({"name":"aipc","version":"1.2.0","tools":rows},ensure_ascii=False,indent=2)+"\n"
    if "--write" in sys.argv:
        for path in (ROOT/"tools.json",ROOT/"aipc"/"tools.json"):
            path.write_text(rendered,encoding="utf-8")
    elif "--gen-table" in sys.argv:
        print("| Group | N |")
        print("|---|---:|")
        from collections import Counter
        for g,n in sorted(Counter(x["category"] for x in rows).items()):
            print(f"| {g} | {n} |")
    else:
        for path in (ROOT/"tools.json",ROOT/"aipc"/"tools.json"):
            assert json.loads(path.read_text(encoding="utf-8"))==json.loads(rendered),str(path)
        for f in ("README.md","README_RU.md"):
            assert f"tools-{len(rows)}-" in (ROOT/f).read_text(encoding="utf-8"),f
    print(f"OK: {len(rows)} actual MCP tools")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
