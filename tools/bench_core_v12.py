"""Offline baseline benchmark; execute from old and new checkouts for comparison.
No genuine desktop, external services, private workspace, or real input.
"""
from pathlib import Path
import tempfile
import os
import statistics
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from aipc import config, server, developer_v12, os_ops, policy

def measure(name, fn, n):
    samples=[]
    for _ in range(5):
        start=time.perf_counter()
        for i in range(n):
            fn(i)
        samples.append((time.perf_counter()-start)*1000/n)
    print(f"{name}: {statistics.median(samples):.3f} ms/op")

def main():
    with tempfile.TemporaryDirectory(prefix="aipc-core-benchmark-") as temp:
        os.environ["AIPC_HOME"]=str(Path(temp)/"config")
        cfg=config.load_config()
        cfg["safety"]["max_calls_per_min"]=10000
        cfg["safety"]["loop_repeat"]=100
        config.save_config(cfg)
        policy.register_trusted_tools({"python_syntax":"read"})
        measure("config",lambda i:config.load_config(),200)
        server._reset_limits()
        server._reset_taint()
        def guarded(i):
            assert server._wrap("python_syntax",developer_v12.python_syntax,f"x={i}\n")["ok"]
        # Distinct AST inputs avoid loop protection.
        measure("guarded pure",guarded,100)
        fixture=Path(temp)/"fixture"
        fixture.mkdir()
        for n in range(2000):
            (fixture/f"file{n}.txt").touch()
        measure("path_allowed",lambda i:policy.check_path_allowed(str(fixture/f"file{i}.txt")),300)
        measure("fs_list 2000",lambda i:os_ops.fs_list(str(fixture)),10)
        measure("fs_find first 50",lambda i:os_ops.fs_find("*.txt",str(fixture),50),10)

if __name__=="__main__":
    main()
