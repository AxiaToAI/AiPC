"""Adversarial fixtures are data only. No test opens a real network connection."""
from __future__ import annotations

import io
import json
import threading
import time

import pytest

from aipc import model_updates as up


def row(mid="lab/test-model", **kw):
    return {"id": mid, "context_length": 8192, "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}, **kw}


def feed(*rows):
    return json.dumps({"data": rows}).encode()


class Clock:
    def __init__(self):
        self.now = 1800000000
    def __call__(self):
        return self.now


def finished(s):
    with s.lock:
        worker = s.thread
    if worker:
        worker.join(timeout=3)
    assert not s.status()["running"]
    return s.status()


def test_defaults_and_reads_have_no_side_effects(tmp_path, monkeypatch):
    home = tmp_path / "not-created"
    s = up.CatalogUpdates(home, fetch=lambda: pytest.fail("unexpected network"))
    assert not s.status()["enabled"] and s.status()["due"]
    assert s.cached_rows() == []
    s.request_refresh()
    assert not home.exists()
    monkeypatch.setenv("AIPC_HOME", str(home))
    assert up.cached_rows() == [] and not up.status()["enabled"]
    assert not home.exists()


def test_only_projected_identifiers_survive(tmp_path):
    payload = feed(row("lab/keep", name="override profile", description="PRIVATE_MARKER", url="https://invalid.example", supports_vision=True, aliases=["gpt-4"], prompt={"a": 1}),
                   row("lab/keep"), row("https://evil.example/x"), row("test/image", architecture={"input_modalities":["text"],"output_modalities":["image"]}))
    published = []
    s = up.CatalogUpdates(tmp_path, fetch=lambda: payload, publisher=published.extend)
    s.request_refresh(manual=True)
    state = finished(s)
    assert not state["enabled"] and state["last_result"] == "updated" and state["count"] == 1
    assert state["rejected_rows"] == {"invalid_id": 1, "invalid_metadata": 0, "not_chat": 1, "duplicate": 1}
    expected = [{"id":"lab/keep","title":"keep","provider":"lab","source":up.SOURCE}]
    assert published == s.cached_rows() == expected
    assert s.status()["registry_synced"] is True
    content = s.cache.read_text()
    assert all(x not in content for x in ("PRIVATE_MARKER", "evil.example", "supports_vision", "gpt-4", "description", "prompt"))
    assert s.status()["last_checked"]


@pytest.mark.parametrize("mid", ["simple", "x/y/z", "x/../y", "x/a..b", "lab/-x", "lab/x?api_key=no", "lab/x%20t", "lab/a b", "lab/x\nrequest", "x/"+"a"*97, "lab/модель", "//a", "x/y:"])
def test_ids_are_strict(mid):
    with pytest.raises(up.InvalidFeed):
        up._records({"data":[row(mid)]})


@pytest.mark.parametrize("bad", [
    {"context_length": True}, {"context_length": -1}, {"context_length": "4096"}, {"context_length": 500000000},
    {"architecture": None}, {"architecture":{"input_modalities":"text","output_modalities":["text"]}},
    {"architecture":{"input_modalities":["text"],"output_modalities":["unknown"]}}, {"architecture":{"input_modalities":[{}],"output_modalities":["text"]}},
    {"architecture":{"input_modalities":["text"],"output_modalities":["text"]*13}},
])
def test_badly_typed_metadata_never_in_catalog(bad):
    ids, counts = up._records({"data":[row("lab/good"),row("lab/bad",**bad)]})
    assert ids == ["lab/good"] and counts["invalid_metadata"] == 1


@pytest.mark.parametrize("p",[
    b'null', b'{}', b'{"data":[]}', b'{"data":"a"}', b'{"data":[{"id":"a/b","id":"a/c"}]}', b'{"data":[NaN]}',
    b'{"data":[1,2,3]}', b'[\xff]', b'['*2000+b']'*2000,
])
def test_invalid_responses_keep_stale_catalog(tmp_path, p):
    s = up.CatalogUpdates(tmp_path, clock=Clock(), fetch=lambda:feed(row()))
    s.request_refresh(manual=True); finished(s)
    good = s.cache.read_bytes()
    s.clock.now += up.TTL + 1
    s.fetch = lambda:p
    s.request_refresh(manual=True)
    end = finished(s)
    assert end["last_result"] == "invalid_response" and end["stale"] and s.cache.read_bytes() == good


def test_limits_do_not_truncate_to_misleading_empty_result(monkeypatch):
    monkeypatch.setattr(up,"MAX_ROWS",2); monkeypatch.setattr(up,"MAX_BYTES",30)
    for payload in ({"data":[row()]*3}, {"data":[row("bad"),row("bad")]}):
        with pytest.raises(up.InvalidFeed): up._records(payload)
    with pytest.raises(up.InvalidFeed): up._strict_json(b" "*31)


def test_ttl_failure_backoff_and_toggle_persist(tmp_path):
    seen = []
    clock = Clock()
    s = up.CatalogUpdates(tmp_path, clock=clock, fetch=lambda: seen.append(1) or feed(row()))
    s.set_enabled(True)
    assert up.CatalogUpdates(tmp_path, clock=clock).status()["enabled"]
    s.request_refresh(); assert finished(s)["last_result"] == "updated"
    clock.now += up.TTL-1
    s.request_refresh(); finished(s); assert seen == [1]
    clock.now += 1
    s.request_refresh(); assert finished(s)["last_result"] == "unchanged" and seen == [1,1]
    def fail():
        raise TimeoutError("do not echo private details")
    clock.now += up.TTL
    s.fetch = fail
    s.request_refresh(); r = finished(s)
    assert r["last_result"] == "offline" and r["due"] and r["stale"] and r["count"] == 1
    # Backoff survives restarting AiPC and does not erase the last success.
    s2 = up.CatalogUpdates(tmp_path, clock=clock, fetch=lambda:pytest.fail("repeated network"))
    s2.request_refresh(); assert finished(s2)["last_result"] == "cooldown"
    clock.now += up.AUTO_BACKOFF+1
    s2.set_enabled(False); s2.request_refresh(); assert not s2.status()["running"] and not s2.status()["enabled"]
    assert s2.cached_rows()[0]["id"] == "lab/test-model"


def test_concurrent_requests_nonblocking_and_cancel_when_disabled(tmp_path):
    arrived, release = threading.Event(),threading.Event()
    calls = []
    def slow():
        calls.append(1); arrived.set(); assert release.wait(2)
        return feed(row())
    s = up.CatalogUpdates(tmp_path, fetch=slow)
    s.set_enabled(True)
    assert s.request_refresh()["running"] and arrived.wait(1)
    assert s.request_refresh(manual=True)["running"]
    # Independent GUI/process object uses a kernel lock, not a local flag only.
    second = up.CatalogUpdates(tmp_path, fetch=lambda:pytest.fail("duplicate transfer"))
    second.request_refresh(manual=True); assert finished(second)["last_result"] == "busy"
    s.set_enabled(False); release.set()
    assert finished(s)["count"] == 0 and not s.cache.exists() and calls == [1]


@pytest.mark.parametrize("corrupt",[
    {"schema_version":True,"source":up.SOURCE,"checked_at":1800000000,"models":[{"id":"a/b"}]},
    {"schema_version":1,"source":"https://other.invalid","checked_at":1800000000,"models":[{"id":"a/b"}]},
    {"schema_version":1,"source":up.SOURCE,"checked_at":False,"models":[{"id":"a/b"}]},
    {"schema_version":1,"source":up.SOURCE,"checked_at":1800009999,"models":[{"id":"a/b"}]},
    {"schema_version":1,"source":up.SOURCE,"checked_at":1800000000,"models":[{"id":"../x"}]},
    {"schema_version":1,"source":up.SOURCE,"checked_at":1800000000,"models":[{"id":"a/b"},{"id":"a/b"}]},
])
def test_untrusted_or_corrupted_cache(tmp_path, corrupt):
    s = up.CatalogUpdates(tmp_path, clock=Clock())
    s.cache.write_text(json.dumps(corrupt))
    assert not s.cached_rows() and s.status()["due"]


def test_cache_projects_display_fields_even_if_locally_corrupted(tmp_path):
    s=up.CatalogUpdates(tmp_path,clock=Clock())
    s.cache.write_text(json.dumps({"schema_version":1,"source":up.SOURCE,"checked_at":s.clock(),"models":[{"id":"a/b","title":"EVIL","provider":"EVIL","source":"EVIL","permissions":"EVIL"}]}))
    assert s.cached_rows() == [{"id":"a/b","provider":"a","title":"b","source":up.SOURCE}]


def test_atomic_replace_failure_preserves_working_catalog(tmp_path, monkeypatch):
    s=up.CatalogUpdates(tmp_path,clock=Clock(),fetch=lambda:feed(row()))
    s.request_refresh(manual=True); finished(s); old=s.cache.read_bytes()
    s.clock.now+=1000
    old_replace=up.os.replace
    def reject(a,b):
        if b==s.cache: raise PermissionError("locked")
        return old_replace(a,b)
    monkeypatch.setattr(up.os,"replace",reject);s.fetch=lambda:feed(row("lab/new"))
    s.request_refresh(manual=True)
    assert finished(s)["last_result"]=="cache_error" and s.cache.read_bytes()==old and not list(tmp_path.glob("*.tmp"))
    

class Response:
    def __init__(self,body=b"{}",status=200,**headers):
        self.payload=io.BytesIO(body);self.status=status;self.headers={"Content-Type":"application/json",**headers}
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def getheader(self,k,d=None):return self.headers.get(k,d)
    def read1(self,n):return self.payload.read(n)


def mock_connection(monkeypatch, response):
    calls=[]
    class Conn:
        def __init__(self,*args,**kw):calls.append(("endpoint",args,kw["timeout"]))
        def request(self,*args,**kw):calls.append(("request",args,kw["headers"]))
        def getresponse(self):return response
        def close(self):calls.append(("closed",))
    monkeypatch.setattr(up.http.client,"HTTPSConnection",Conn)
    return calls


def test_transport_exact_endpoint_headers_and_no_secret(monkeypatch):
    monkeypatch.setenv("HF_TOKEN","test-not-a-real-secret");monkeypatch.setenv("HTTPS_PROXY","https://secret.invalid")
    calls=mock_connection(monkeypatch,Response())
    assert up._get_once()==b"{}"
    assert calls==[("endpoint",("openrouter.ai",443),up.CONNECT_SECONDS),("request",("GET","/api/v1/models"),{"Accept":"application/json","Accept-Encoding":"identity","User-Agent":"AiPC-ModelCatalog/1"}),("closed",)]


@pytest.mark.parametrize("resp", [Response(status=301,Location="https://example.invalid"),Response(status=302,Location="/v1/other"),
    Response(status=307,Location="http://127.0.0.1/"),Response(**{"Content-Type":"text/html"}),Response(**{"Content-Encoding":"gzip"}),
    Response(**{"Content-Length":"999999999"}),Response(**{"Content-Length":"-1"}),Response(**{"Content-Length":"10"})])
def test_no_redirect_following_or_unbounded_body(monkeypatch,resp):
    calls=mock_connection(monkeypatch,resp)
    with pytest.raises(up.InvalidFeed):up._get_once()
    assert len(calls)==3 and calls[-1]==("closed",)


def test_body_limit_without_content_length(monkeypatch):
    monkeypatch.setattr(up,"MAX_BYTES",32);mock_connection(monkeypatch,Response(b"a"*33))
    with pytest.raises(up.InvalidFeed):up._get_once()


def test_transport_timeout_returns_and_prevents_parallel_stuck_resolvers(monkeypatch):
    gate=threading.Event()
    def blocked():
        gate.wait(2)
        return b"{}"
    monkeypatch.setattr(up,"_get_once",blocked);monkeypatch.setattr(up,"MAX_SECONDS",0.05)
    try:
        with pytest.raises(TimeoutError):up._download()
        with pytest.raises(TimeoutError):up._download()
    finally:
        gate.set()
    with up._WIRE_SLOT: pass


def test_publish_failure_does_not_destroy_successful_cache(tmp_path):
    def fail(rows):raise RuntimeError("local registry unavailable")
    s=up.CatalogUpdates(tmp_path,fetch=lambda:feed(row()),publisher=fail)
    s.request_refresh(manual=True)
    state=finished(s)
    assert state["count"]==1 and state["last_result"]=="updated" and state["registry_synced"] is False



def test_catalog_delta_and_real_registry_on_safe_fixture(tmp_path, monkeypatch):
    from aipc import model_registry as registry
    monkeypatch.setattr(registry, "_state", None)
    monkeypatch.setenv("AIPC_HOME", str(tmp_path))
    sandbox_id = "fixture-vendor/never-seen-catalog-fixture"
    clock=Clock();clock.now=int(time.time())-600
    s=up.CatalogUpdates(tmp_path,clock=clock,fetch=lambda:feed(row(sandbox_id,description="DISCARD",permissions=["danger"])),publisher=registry.install_discovery)
    s.request_refresh(manual=True)
    state=finished(s)
    assert state["registry_extra"] == 1 and state["added_since_previous"] is None
    d=registry.lookup_model(sandbox_id)
    assert d["status"]=="discovered" and not d["tested"] and all(v is None for v in d["capabilities"].values())
    assert d["source"]==up.SOURCE and "DISCARD" not in repr(d)
    # Force a fresh registry snapshot: discovers only the local data, no wire.
    monkeypatch.setattr(registry, "_state", None)
    assert registry.lookup_model(sandbox_id)["status"]=="discovered"
    s.clock.now+=120;s.fetch=lambda:feed(row("fixture-vendor/a"),row("fixture-vendor/b"))
    s.request_refresh(manual=True);state=finished(s)
    assert (state["added_since_previous"],state["removed_since_previous"],state["registry_extra"])==(2,1,2)
    assert registry.lookup_model(sandbox_id)["status"]!="discovered"
    reopened=up.CatalogUpdates(tmp_path,clock=s.clock).status()
    assert reopened["added_since_previous"]==2 and reopened["removed_since_previous"]==1


def test_settings_entrypoints_with_real_service_and_registry(tmp_path, monkeypatch):
    from aipc import desktop_adapters as desktop, model_registry
    monkeypatch.setenv("AIPC_HOME",str(tmp_path))
    monkeypatch.setattr(model_registry,"_state",None)
    observed=[]
    clock=Clock(); clock.now=int(time.time())-7200
    s=up.CatalogUpdates(tmp_path, clock=clock, fetch=lambda:observed.append("anonymous") or feed(row("lab/settings-smoke")), publisher=model_registry.install_discovery)
    monkeypatch.setattr(up,"_default",s)
    desktop.on_start()
    assert observed==[] and not desktop.updates("status")["enabled"]
    desktop.updates("check")
    assert finished(s)["registry_synced"]
    assert desktop.updates()["count"] == 1 and not desktop.updates()["enabled"]
    assert model_registry.lookup_model("lab/settings-smoke")["status"]=="discovered"
    desktop.updates("enable")
    desktop.on_start()
    assert observed==["anonymous"] and desktop.updates()["enabled"]
    clock.now+=up.TTL+1
    desktop.on_start();finished(s)
    assert observed==["anonymous","anonymous"]
    desktop.updates("disable")
    clock.now+=up.TTL+1;desktop.on_start()
    assert observed==["anonymous","anonymous"] and not s.status()["enabled"]

