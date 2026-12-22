"""Offline before/after benchmark of the selected-window vision/semantic pipeline.

From root: python -m tests.bench_vision_semantic_adaptive --baseline <previous_source>
Use only invented 1080p images & accessibility controls; never capture a real window.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import itertools
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
import weakref
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.bench_vision import fixture as image_fixture, VirtualClock
from tools.bench_semantic_v12 import fixture as ui_fixture
from PIL import __version__ as PILLOW
try:
    import psutil
except ImportError:
    psutil = None


def load(path, name):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    sys.modules[name] = m
    s.loader.exec_module(m)
    return m


def summary(samples):
    ordered = sorted(samples)
    return {"median": round(statistics.median(ordered), 3),
            "p95_nearest_rank": round(ordered[math.ceil(.95*len(ordered))-1], 3),
            "n": len(ordered)}


def vis(m, images, keyframes, *, paced=False, measure_live=False):
    items = itertools.cycle(images)
    v = VirtualClock()
    refs = []
    peak_full = 0

    def read():
        nonlocal peak_full
        im = next(items).copy()
        if measure_live:
            refs.append(weakref.ref(im))
            refs[:] = [r for r in refs if r() is not None]
            peak_full = max(peak_full, sum(bool(i and i.size == (1920,1080)) for i in (r() for r in refs)))
        return im

    begin = time.perf_counter_ns()
    frames, stats = m._observe(read, lambda: None, 2000, 60, keyframes, 640,
              **({} if paced else {"clock": v.read, "sleep": v.sleep}))
    jpeg, stamps = [], []
    for f in frames:
        fp = io.BytesIO()
        f.image.save(fp, "JPEG", quality=76, optimize=False)
        jpeg.append(fp.getvalue())
        stamps.append(f.t_ms)
    elapsed = (time.perf_counter_ns()-begin)/1e6
    stable = {"sampled": stats["sampled_frames"], "changed": stats["change_candidates"],
              "stamps_ms": stamps, "bytes": [len(s) for s in jpeg],
              "hashes": [hashlib.sha256(s).hexdigest() for s in jpeg]}
    return elapsed, stable, (peak_full, stats["measured_local_fps"])


def mem_probe(revision, scene):
    m = load(revision / "aipc" / "vision_v12.py", "_memory_vision")
    base, moving = image_fixture()
    # Resolve lazy encoders before the sampled burst.
    tmp = io.BytesIO()
    base.resize((128,128)).save(tmp,"JPEG")
    proc = psutil.Process() if psutil else None
    peak_before = proc.memory_info().peak_wset if proc else None
    res = vis(m, [base] if scene=="static" else moving, 3, measure_live=True)
    peak_after = proc.memory_info().peak_wset if proc else None
    print(json.dumps({"peak_process_working_set_bytes":peak_after,
           "increase_on_warmed_fixture_bytes": peak_after-peak_before if proc else None,
           "peak_live_full_resolution_source_objects":res[2][0]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=13)
    parser.add_argument("--memory", choices=("static","moving"))
    args=parser.parse_args()
    basepath=args.baseline.resolve()
    if args.memory:
        return mem_probe(basepath, args.memory)
    assert 5<=args.repeats<=31
    roots=[basepath,ROOT]
    mm = [load(p/"aipc"/"semantic_v12.py","_sem_fixture"+str(i)) for i,p in enumerate(roots)]
    vv = [load(p/"aipc"/"vision_v12.py","_vis_fixture"+str(i)) for i,p in enumerate(roots)]
    cases = [ui_fixture(m) for m in mm]
    report={"python":platform.python_version(),"pillow":PILLOW,"os":platform.platform(),
            "clock":"perf_counter_ns; wall time", "semantic":{}, "vision":{}}
    # Alternate order, warm each case, tight timer windows include all public
    # semantic helper and snapshot validation code, but no real UIA procedure.
    for name in cases[0]:
        fs = [c[name] for c in cases]; initial = [f() for f in fs]
        assert initial[0]==initial[1] and initial[0]["ok"]
        js=json.dumps(initial[0],ensure_ascii=False,separators=(",",":")).encode()
        timing=[[],[]]
        for r in range(31):
            for i in (range(2) if r%2==0 else (1,0)):
                for _ in range(2): fs[i]()
                t=time.perf_counter_ns()
                for _ in range(24): fs[i]()
                timing[i].append((time.perf_counter_ns()-t)/(1000*24))
        report["semantic"][name]={"microseconds_per_call_batched":[summary(x) for x in timing],
                                  "same_response_bytes":len(js),"sha256":hashlib.sha256(js).hexdigest()}
    # Measure peak Python heap per *public* fresh observation + first page.
    heap=[]
    for i,m in enumerate(mm):
        f=ui_fixture(m)["cold_open_page100"]
        sample=[]
        for _ in range(11):
            tracemalloc.start()
            f()
            _,peak=tracemalloc.get_traced_memory()
            tracemalloc.stop();sample.append(peak)
        heap.append(summary(sample))
    report["cold_open_page100_python_heap_peak_bytes"] = heap
    base,moving=image_fixture()
    for scene,images,k in (("static",[base],2),("moving",moving,3)):
        timing=[[],[]]; digest=None
        for r in range(args.repeats+1):
            for i in (range(2) if r%2==0 else (1,0)):
                elapsed,stable,_=vis(vv[i],images,k)
                if digest is None:digest=stable
                assert stable==digest
                if r:timing[i].append(elapsed)
        paced=[vis(m,images,k,paced=True) for m in vv]
        # Independent new processes for working sets, no shared interpreter peaks.
        memory=[]
        for p in roots:
            mem=subprocess.check_output([sys.executable,"-B",str(Path(__file__).resolve()),
                    "--baseline",str(p),"--memory",scene],text=True)
            memory.append(json.loads(mem))
        report["vision"][scene]={"wall_ms_per_120_sample_burst":[summary(s) for s in timing],
            "virtual_schedule_identical":digest,"paced_60hz_2s_rates":[s[2][1] for s in paced],
            "memory":memory}
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

