import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw

from aipc import vision_v12 as v


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        assert seconds >= 0
        self.now += seconds


def sample(colors, *, cost=.001, fps=60, ms=600, n=2, edge=320, check=lambda: None):
    clock = Clock()
    seq = iter(colors)
    color = "black"
    def read():
        nonlocal color
        color = next(seq, color)
        clock.sleep(cost)
        return Image.new("RGB", (640, 360), color)
    return v._observe(read, check, ms, fps, n, edge, clock, clock.sleep)


def test_static_scene_one_bounded_frame_and_honest_local_rate():
    out, stats = sample(["black"], n=3)
    assert len(out) == stats["selected_frames"] == stats["change_candidates"] == 1
    assert out[0].image.size == (320, 180)
    assert stats["sampled_frames"] == 36
    assert stats["measured_local_fps"] == 60 and stats["model_fps"] is None


def test_slow_backend_reports_actual_not_target_fps():
    _, stats = sample(["red"], cost=.045, fps=120)
    assert stats["target_fps"] == 120
    assert 10 < stats["measured_local_fps"] < 24
    assert stats["sampled_frames"] < 15


def test_shots_are_bounded_ordered_include_start_and_end():
    out, stats = sample(["black","white","red","green","blue","black","yellow"], n=3)
    assert len(out) == 3 < stats["change_candidates"]
    assert out[0].image.getpixel((0,0)) == (0,0,0)
    assert out[-1].image.getpixel((0,0)) == (255,255,0)
    assert [f.t_ms for f in out] == sorted(f.t_ms for f in out)


def test_one_keyframe_means_latest_change_and_no_upscale():
    out, _ = sample(["black","red"], n=1, edge=768)
    assert out[0].image.size == (640, 360)
    assert out[0].image.getpixel((0,0)) == (255,0,0)


def test_localized_visible_change_not_lost():
    clock = Clock()
    t = [0]
    def read():
        t[0] += 1
        img = Image.new("RGB", (640,360))
        if t[0] >= 2:
            ImageDraw.Draw(img).rectangle((130, 100, 175, 130), fill="white")
        clock.sleep(.001)
        return img
    out, _ = v._observe(read, lambda: None, 100, 60, 2, 320, clock, clock.sleep)
    assert len(out) == 2


def test_subtle_noise_collapses_but_slow_cumulative_change_detected():
    out, _ = sample([(10,10,10),(11,11,11)], n=3)
    assert len(out) == 1
    out, stats = sample([(v,v,v) for v in range(10,30)], n=3)
    assert stats["change_candidates"] > 4


def test_capture_guard_before_and_after_read_discards_everything():
    called = []
    def check():
        called.append(1)
        if len(called) == 2:
            raise v._Stop("window_changed")
    with pytest.raises(v._Stop, match="window_changed"):
        sample(["red"], check=check)


def test_first_frame_exceeding_deadline_discarded():
    with pytest.raises(v._Stop, match="no_frames"):
        sample(["red"], cost=.25, ms=100)


@pytest.mark.parametrize("kwargs", [
    {"duration_ms":0}, {"duration_ms":2001}, {"target_fps":-1},
    {"target_fps":121}, {"target_fps":True}, {"max_edge":9000},
    {"max_frames":4}, {"duration_ms":float("inf")}, {"max_frames":"2"}])
def test_bad_arguments_never_open_capture(kwargs):
    assert v.observe_foreground(**kwargs)["reason"] == "bad_arg"


def test_no_screen_fallback_on_unsupported_platform(monkeypatch):
    monkeypatch.setattr(v.sys, "platform", "linux")
    assert not v.vision_caps()["backend_installed"]
    assert v.observe_foreground()["reason"] == "unsupported_platform"


class FakeWin:
    def __init__(self):
        self.target = (12, 34, "Example drawing")
        self.api = SimpleNamespace(GetForegroundWindow=lambda:12)

    def state(self):
        return self.target

    def key(self, keycode):
        return False

    def select(self, cancelled):
        return self.target

    def banner(self, text):
        return v.contextlib.nullcontext()


def fake_ui(monkeypatch):
    from PIL import ImageGrab
    from aipc import panic, policy
    # Patch OS flags only after optional backend imports, never touch host GUI.
    monkeypatch.setattr(v.sys, "platform", "win32")
    monkeypatch.setattr(v, "_has_window_backend", lambda: True)
    monkeypatch.setattr(v, "_LAST_END", float("-inf"))
    win = FakeWin()
    monkeypatch.setattr(v, "_Windows", lambda:win)
    monkeypatch.setattr(panic, "is_set", lambda:False)
    monkeypatch.setattr(policy, "window_is_sensitive", lambda title: "password" in title)
    hits = []
    def read(*,window):
        assert window == win.target[0]
        hits.append("read")
        return Image.new("RGB",(300,200),"orange")
    monkeypatch.setattr(ImageGrab,"grab",read)
    return win,hits


def test_deny_selection_or_review_never_releases_pixels(monkeypatch):
    _, hits = fake_ui(monkeypatch)
    def deny(*args):
        raise v._Stop("cancelled")
    monkeypatch.setattr(v,"_dialog",deny)
    assert v.observe_foreground()["reason"] == "cancelled"
    assert not hits
    monkeypatch.setattr(v, "_LAST_END", float("-inf"))
    def reject_review(title, *args):
        if "Review" in title:
            raise v._Stop("cancelled")
    monkeypatch.setattr(v,"_dialog",reject_review)
    res = v.observe_foreground(duration_ms=100,target_fps=20)
    assert res["reason"] == "cancelled" and "frames" not in res and hits


def test_sensitive_target_or_panic_no_capture(monkeypatch):
    from aipc import panic
    win,hits = fake_ui(monkeypatch)
    win.target = (12,34,"password manager")
    monkeypatch.setattr(v,"_dialog",lambda *args: pytest.fail("no dialog"))
    assert v.observe_foreground()["reason"] == "sensitive_window" and not hits
    monkeypatch.setattr(v, "_LAST_END", float("-inf"))
    monkeypatch.setattr(panic,"is_set",lambda:True)
    assert v.observe_foreground()["reason"] == "cancelled" and not hits


def test_approved_images_have_metadata_and_no_target_identifiers(monkeypatch):
    _, hits = fake_ui(monkeypatch)
    dialogs=[]
    monkeypatch.setattr(v, "_dialog",lambda *args:dialogs.append(args[0]))
    result=v.observe_foreground(duration_ms=100,target_fps=15,max_edge=128)
    assert result["ok"] and result["untrusted"] and result["source"] == "screen"
    assert len(dialogs)==2 and len(hits)>=1
    assert "Example drawing" not in str(result) and "hwnd" not in str(result)
    frame=result["frames"][0]
    assert frame["width"]==128
    raw=v.base64.b64decode(frame["image_b64"])
    assert len(raw)==frame["bytes"]
    assert Image.open(v.io.BytesIO(raw)).format=="JPEG"


def test_panic_after_consent_discards_pending_output(monkeypatch):
    from aipc import panic
    _,hits=fake_ui(monkeypatch)
    def dialog(title,*args):
        if "Review" in title:
            monkeypatch.setattr(panic,"is_set",lambda:True)
    monkeypatch.setattr(v,"_dialog",dialog)
    result=v.observe_foreground(duration_ms=100,target_fps=15)
    assert result["reason"]=="cancelled" and "frames" not in result and hits


def test_banner_title_untrusted_and_review_lock():
    assert v._display_title("Window\n\u202eYes\x00") == "Window Yes"
    assert len(v._display_title("a"*900)) == 120
    assert not v.review_in_progress()
    with v._LOCK:
        assert v.review_in_progress()


def test_repeated_grid_skips_histogram_not_authorization(monkeypatch):
    from PIL import ImageChops
    clock = Clock()
    calls = {"reads": 0, "checks": 0, "hist": 0}
    original = ImageChops.difference

    def counted(*args):
        calls["hist"] += 1
        return original(*args)

    def read():
        calls["reads"] += 1
        return Image.new("RGB", (192, 128), (12, 30, 44))

    def guard():
        calls["checks"] += 1
        if calls["reads"] >= 40:
            raise v._Stop("cancelled")

    monkeypatch.setattr(ImageChops, "difference", counted)
    with pytest.raises(v._Stop, match="cancelled"):
        v._observe(read, guard, 2000, 60, 3, 128, clock, clock.sleep)
    assert calls["hist"] == 0
    assert calls["reads"] == 40 and calls["checks"] >= 2 * calls["reads"]


def test_single_keyframe_filters_only_the_released_candidate(monkeypatch):
    calls = []
    real = Image.Image.thumbnail

    def counted(self, *args, **kwargs):
        calls.append(self.size)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "thumbnail", counted)
    out, stats = sample(["black", "red", "green", "white"], n=1)
    assert stats["change_candidates"] == 4 and len(calls) == 1
    assert len(out) == 1 and out[0].image.getpixel((1,1)) == (255,255,255)


def test_one_keyframe_changes_only_on_accumulated_real_signal():
    # A previous rejected grid must not become the reference for slow changes.
    out, stats = sample([(10,10,10),(11,11,11),(11,11,11),(12,12,12),
                         (12,12,12),(13,13,13)], n=3)
    assert stats["change_candidates"] == 2
    assert [f.image.getpixel((1,1)) for f in out] == [(10,10,10),(12,12,12)]


def test_reduction_preserves_text_like_strokes_without_increasing_frame_budget():
    from PIL import ImageChops, ImageStat
    clock = Clock()
    art = Image.new("RGB", (768,432), (22,33,44))
    d = ImageDraw.Draw(art)
    for i in range(8):
        d.text((70, 18 + 46*i), f"{i:02}  Choose a document   Open", fill="white")
        d.rectangle((15,18+46*i,50,23+46*i), fill=(120,180,220))
    ref = art.resize((256,144), Image.Resampling.LANCZOS, reducing_gap=2.0)
    out, _ = v._observe(art.copy, lambda: None, 100, 30, 2, 256, clock, clock.sleep)
    assert [x.image.size for x in out] == [(256,144)]
    assert max(ImageStat.Stat(ImageChops.difference(ref, out[0].image)).mean) < 3


def test_static_full_frame_is_released_before_the_next_read():
    import weakref
    clock = Clock()
    refs, live_before_read = [], []
    def read():
        live_before_read.append(sum(1 for r in refs if r() is not None and r().width == 640))
        img = Image.new("RGB", (640, 360), "navy")
        refs.append(weakref.ref(img))
        return img
    result, info = v._observe(read, lambda: None, 300, 60, 2, 128, clock, clock.sleep)
    assert info["sampled_frames"] == len(refs) == 18
    assert len(result) == 1 and not any(live_before_read)
