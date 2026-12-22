"""Local-only prompt measurements. Optional token counts use an installed tokenizer.

Run: python -m tools.bench_adaptive_prompts [--tokenizer cl100k_base]
The optional tokenizer may obtain its official vocabulary on first use; never
send prompts to a service. There are no production tokenizer dependencies.
"""
import argparse
from collections import Counter
import json
from timeit import repeat

from aipc import model_registry as registry
from aipc import prompt_profiles as pp

def measure(encode=None):
    registry.install_discovery([])
    model_rows=list(registry._base()[0].values())
    texts={pp.compile_prompt(r.id)["text"] for r in model_rows}
    canonical=[r for r in model_rows if r.status=="documented"]
    selections={pp.compile_prompt(m.id,h,p)["text"] for m in canonical for h in pp._HOST for p in pp._PROFILE}
    timers={}
    for name,fn,number in (
        ("lookup",lambda:registry.lookup_model("gpt-6.3-astra"),1000),
        ("compile",lambda:pp.compile_prompt("gpt-6.3-astra","codex"),1000),
        ("search",lambda:registry.search_models("qwen",limit=30),120)):
        fn()
        timers[name]=round(min(repeat(fn,number=number,repeat=5))*1e6/number,2)
    result={"model_ids":len(model_rows),"status":dict(Counter(r.status for r in model_rows)),
            "normalized_aliases":sum(x is not None for x in registry._base()[1].values()),
            "distinct_compact_generic_texts":len(texts),"distinct_documented_hostkind_profile_texts":len(selections),
            "compact_generic_utf8_bytes":[min(len(t.encode()) for t in texts),max(len(t.encode()) for t in texts)],
            "warm_best_of_five_microseconds":timers,"tested_live_models":0}
    if encode:
        result["compact_generic_tokens"]=[min(len(encode(t)) for t in texts),max(len(encode(t)) for t in texts)]
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--tokenizer",choices=("cl100k_base","o200k_base"))
    args=p.parse_args()
    if args.tokenizer:
        import tiktoken
        encode=tiktoken.get_encoding(args.tokenizer).encode
    else:encode=None
    print(json.dumps(measure(encode),indent=2))
