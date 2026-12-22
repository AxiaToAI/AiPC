from fnmatch import fnmatch
from pathlib import Path
from aipc import policy,config,os_ops

def old_deny(value, patterns, keys_ok):
    norm=value.replace("\\","/").casefold().rstrip("/")
    parts=norm.split("/")
    candidates=["/"+"/".join(parts[:n]).lstrip("/") for n in range(1,len(parts)+1)]
    for pat in patterns:
        p=str(pat).replace("\\","/").casefold()
        if not p or (keys_ok and p in policy.SSH_KEY_PATTERNS):
            continue
        p=p.removesuffix("/**")
        for item in candidates:
            if fnmatch(item,p) or fnmatch(item.lstrip("/"),p) or ("/" not in p and fnmatch(item.rsplit("/",1)[-1],p)):
                return True
    return False

def test_compiled_path_policy_same_results():
    paths=["/home/user/.ssh", "/home/user/.ssh/test", "/project/.env", "C:\\Windows\\System32\\config", "some/test.pem", "notes.txt",
           "/project/safe/cookies", "C:\\a\\foo.txt", "", "a/BAR.TXT", "/tmp/file-7", "/tmp/file-abc", "/.git/HEAD"]
    patterns=config.DEFAULTS["safety"]["deny_paths"]
    for pats in (patterns,patterns+["**/file-[0-9]","**/[a-z][a-z][a-z].txt","**/foo*"],["**/*.txt"],[]):
        for path in paths:
            for keys_ok in (True,False):
                assert bool(policy._deny_path_pattern(path,pats,keys_ok))==old_deny(path,pats,keys_ok)

def test_scandir_list_and_stream_find(tmp_path,monkeypatch):
    monkeypatch.setenv("AIPC_HOME",str(tmp_path/"private"))
    p=tmp_path/"fixture";p.mkdir()
    for i in range(2010):
        (p/f"f{i}.txt").touch()
    listing=os_ops.fs_list(str(p))
    assert listing["ok"] and listing["truncated"] and len(listing["items"])==2000
    result=os_ops.fs_find("*.txt",str(p),max_results=20)
    assert result["ok"] and len(result["found"])==20 and result["truncated"]

def test_core_rechecks_policy_after_long_confirmation(monkeypatch):
    from aipc import server, notify
    cfg=config.load_config()
    cfg["mode"]="ask";config.save_config(cfg)
    monkeypatch.setattr(server,"_active_window_title",lambda:"Synthetic editor")
    def approve_during_readonly(*_args,**_kwargs):
        config.save_config({**config.load_config(),"mode":"read-only"})
        return "once"
    monkeypatch.setattr(notify,"confirm_action",approve_during_readonly)
    calls=[]
    server._reset_limits()
    result=server._wrap("fs_delete",lambda *a,**k: calls.append(1) or {"ok":True},path="example.txt")
    assert result["reason"]=="denied" and calls==[]

def test_core_rechecks_panic_after_dialog(monkeypatch):
    from aipc import server, notify, panic
    cfg=config.load_config();cfg["mode"]="ask";config.save_config(cfg)
    monkeypatch.setattr(server,"_active_window_title",lambda:"Synthetic editor")
    def approve_during_panic(*_args,**_kwargs):
        panic.set_panic("fixture")
        return "once"
    monkeypatch.setattr(notify,"confirm_action",approve_during_panic)
    calls=[]
    server._reset_limits()
    result=server._wrap("fs_delete",lambda *a,**k: calls.append(1) or {"ok":True},path="example.txt")
    assert result["reason"]=="denied" and calls==[]
