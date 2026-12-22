"""Private-data-free, in-memory before/after comparison. No source under test is executed.
Run: python tests/bench_workspace_adaptive.py --baseline <original_source>.
"""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import platform
import statistics
import time

def load(d,name,tag):
    spec=importlib.util.spec_from_file_location(name+tag,d/"aipc"/(name+"_v12.py"))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def main():
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True)
    opt=p.parse_args();root=Path(__file__).resolve().parents[1]
    fixture="\n".join(f"branch {i} | save the test item and report its progress"+("   " if i%7==0 else "") for i in range(360))
    mixed=fixture.replace("progress","\u4e2d\u6587\u200b").replace("item","it\u00a0em")
    obj=json.dumps([{"record":i,"line_items":[i,-i,None,"demo"]} for i in range(260)],separators=(",",":"))
    other=obj.replace('"record":246','"record":923')
    cells=",".join("c"+str(j) for j in range(18))+"\n"+"\n".join(",".join(str((i+j)%123) if (i+j)%6 else "" for j in range(18)) for i in range(280))
    src="\n".join(f"class C{i}:\n    def evaluate(self, item: int, y=2):\n        import math\n        import math\n        return [v+y for v in range(item*2-3) if v%4]\n" for i in range(45))
    nums=[i%17-8 for i in range(1024)]
    cases=[
          (0,"text_whitespace_audit",(fixture,)),(0,"text_whitespace_audit",(mixed,)),
          (0,"text_chunk",(fixture,800,1024)),
          (0,"json_changes",(obj,obj)),(0,"json_changes",(obj,other)),
          (0,"json_structure",(obj,)),(0,"table_shape",(cells,)),
          (0,"weighted_average",(nums,[abs(x)+1 for x in nums])),
          (1,"python_definitions",(src,)),(1,"python_imports",(src,)),
          (1,"python_complexity",(src,)),(1,"text_unicode_summary",(mixed*3,)),
          (1,"text_unicode_summary",("".join(chr(0x4e00+i) for i in range(2000)),)),
          (1,"text_unicode_summary",("",))]
    mods=[tuple(load(d,n,str(idx)) for n in ("workspace","developer")) for idx,d in enumerate((opt.baseline,root))]
    report=[]
    for j,(k,name,args) in enumerate(cases):
        funcs=[getattr(pair[k],name) for pair in mods]
        ref=[json.dumps(f(*args),ensure_ascii=False,separators=(",",":"),allow_nan=False).encode() for f in funcs]
        assert ref[0]==ref[1] and json.loads(ref[0])["ok"],name
        ms=[[],[]]
        for r in range(20):
            for h in (range(2) if r%2==0 else (1,0)):
                fn=funcs[h];t=time.perf_counter_ns()
                for _ in range(7): fn(*args)
                dt=(time.perf_counter_ns()-t)/7000
                if r:ms[h].append(dt)
        report.append({"case":str(j)+":"+name,"median_us":[round(statistics.median(x),2) for x in ms],
            "p95_batch_us":[round(sorted(x)[math.ceil(.95*len(x))-1],2) for x in ms],
            "equal_response_bytes":len(ref[0]),"sha256":hashlib.sha256(ref[0]).hexdigest()})
    print(json.dumps({"python":platform.python_version(),"batch":7,"batches":19,"input":"generated, local only",
                      "cases":report},indent=2))
if __name__=="__main__":main()

