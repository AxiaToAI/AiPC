"""Reproducible, offline observation microbenchmark (no screen, no network).

From a source checkout: python -m tools.bench_vision [--repeats 8] [--paced]
Use the same script and dependencies against both revisions. Only byte-buffer
copies, sampling, keyframe selection, resizing and JPEG packing are timed;
--paced adds scheduler waits and reports real elapsed seconds and process CPU.
No window is opened. Results do not represent actual Win32 or model throughput.
"""
from __future__ import annotations

import argparse
import io
import itertools
import json
import platform
import statistics
import time

from PIL import Image, ImageDraw, __version__ as pillow_version
from aipc.vision_v12 import _observe


class VirtualClock:
    def __init__(self):
        self.now = 0.0

    def read(self):
        return self.now

    def sleep(self, interval):
        self.now += interval


def fixture():
    base = Image.new("RGB", (1920,1080), "#182333")
    draw = ImageDraw.Draw(base)
    for i in range(36):
        y = 25+i*28
        draw.rectangle((15,y,330,y+8), fill="#415f77")
        draw.text((345,y-2), f"Work queue / Edit   Status   Job {i:03d}     Select a task to continue.",
                  fill="#cee3ef")
        for j, color in enumerate(("#77bdef", "#62bc8a", "#986dd4")):
            draw.line((880+j*230,y,955+j*230,y), fill=color, width=2)
    scenes = []
    for i in range(18):
        x, y = 60+(i*101)%1440, 200+(i*48)%540
        scene = base.copy()
        ImageDraw.Draw(scene).rectangle((x,y,x+160,y+100), fill="#ffa021")
        scenes.append(scene)
    return base, scenes


def burst(images, keyframes, fps=60, paced=False):
    items = itertools.cycle(images)
    virtual = VirtualClock()
    scheduler = {} if paced else {"clock": virtual.read, "sleep": virtual.sleep}
    start, cpu = time.perf_counter(), time.process_time()
    frames, stats = _observe(lambda: next(items).copy(), lambda: None,
                             2000, fps, keyframes, 640, **scheduler)
    sizes = []
    for frame in frames:
        with io.BytesIO() as buf:
            frame.image.save(buf, "JPEG", quality=76, optimize=False)
            sizes.append(buf.tell())
    return {"elapsed_ms": round(1000*(time.perf_counter()-start), 2),
            "cpu_ms": round(1000*(time.process_time()-cpu), 2),
            "sampled": stats["sampled_frames"], "changed": stats["change_candidates"],
            "stamps_ms": [f.t_ms for f in frames], "output_jpeg_bytes": sizes,
            "measured_local_fps": stats["measured_local_fps"] if paced else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=8, choices=range(1,21), metavar="1..20")
    parser.add_argument("--paced", action="store_true", help="use real clocks for an extra 60/120-Hz moving scene")
    args = parser.parse_args()
    base, moving = fixture()
    report = {"python": platform.python_version(), "pillow": pillow_version,
              "source": "synthetic 1920x1080 RGB copy; never a screen capture", "cases": []}
    for label, inputs, count in (("static",[base],2),("moving",moving,1),("moving",moving,2),("moving",moving,3)):
        burst(inputs, count)  # warm imports, encoder and page cache
        results = [burst(inputs, count) for _ in range(args.repeats)]
        report["cases"].append({"scene": label, "max_frames":count, "runs": args.repeats,
            "median_elapsed_ms": round(statistics.median(r["elapsed_ms"] for r in results), 2),
            "median_cpu_ms": round(statistics.median(r["cpu_ms"] for r in results), 2),
            "sampled": results[0]["sampled"], "changed": results[0]["changed"],
            "stamps_ms": results[0]["stamps_ms"], "output_jpeg_bytes": results[0]["output_jpeg_bytes"]})
    if args.paced:
        report["paced_moving"] = {str(fps): burst(moving, 3, fps=fps, paced=True) for fps in (60, 120)}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
