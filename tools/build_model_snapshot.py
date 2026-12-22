"""Maintainer-only refresh of the packaged catalog. Public model *names* only.

Run intentionally from this checkout. No auth, weights, model code, user prompts
or user data. Runtime never calls this script. No redirects to arbitrary hosts.
"""
import argparse
import concurrent.futures
import json
import re
import urllib.parse as u
import urllib.request as net
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTER = 'https://openrouter.ai/api/v1/models'
AUTHORS = ('Qwen','google','mistralai','deepseek-ai','meta-llama','microsoft',
           'CohereLabs','CohereForAI','allenai','HuggingFaceTB','HuggingFaceH4',
           'tiiuae','ibm-granite','nvidia','NousResearch','zai-org','moonshotai',
           'OpenGVLab','THUDM','01-ai','MiniMaxAI','baidu','BAAI','databricks',
           'internlm','openbmb','Nanbeige','TaichuAI','axia-ai','arcee-ai','Salesforce','upstage','stabilityai','bigscience','bigcode','Open-Orca','OpenAssistant','tencent','Nexusflow','ServiceNow','apple','inclusionAI','XiaomiMiMo','HuggingFaceM4','perplexity-ai','baichuan-inc','xverse','LiquidAI','deepcogito','stepfun-ai','LGAI-EXAONE','SakanaAI','CohereForAI','tiiuae','AI21Labs','openai')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,62}/[A-Za-z0-9][A-Za-z0-9_.+-]{0,109}\Z')
DROP = re.compile(r'(?:^|[-_.:/])(?:gguf|awq|gptq|fp8|fp4|nvfp4|mxfp4|bf16|int[348]|bnb|mlx|onnx|nemo|exl2|ggml|aqlm|qat|gguf|lora|adapter|checkpoint|ckpt|eagle[0-9]*|medusa|draft|test|dummy|abliterated|uncensored|jailbreak|safety|guard|embedding|embed|reward|reranker|moderation|distilabel|dataset|experimental|intermediate|slerp)(?:[-_.:/]|$)',re.I)
# Avoid inflating the catalog with many training-stage, quantization, serving
# layout, multistep sampler, or reward/projection artifacts. This is a conservative
# name filter, not a verification that every surviving endpoint is available.
NON_CHAT_VARIANT = re.compile(r'(?:^|[-_.:/])(?:base|truebase|baseline|pretrained|pretrain|pt|paddle|tp[0-9]+|[0-9]+[-_]?bits?|w[0-9]+a[0-9]+|q[2-8](?:_k_[sml])?|int[0-9]+|float[0-9]+|f(?:16|32)|sft|dpo|grpo|ppo|rm|stage[-_]?[0-9]+|step[-_]?[0-9]+|nfe[0-9]+|dflash|mtp|eagle[0-9.]*|thousand|epoch[0-9.]*)(?:[-_.:/]|$)|reward|rerank|embedding|quantiz|abliterat|uncensor|jailbreak', re.I)
CHAT = re.compile(r'instruct|(?:^|[-_.])(?:it|chat|assistant|coder|r1|tulu|command|think|thinking|reasoning|hermes|glm|kimi|magistral)(?:[-_.]|$)',re.I)
def valid(k):
    return isinstance(k,str) and ID.fullmatch(k) and '..' not in k and not DROP.search(k) and not NON_CHAT_VARIANT.search(k)
def get(url):
    class FixedRedirects(net.HTTPRedirectHandler):
        def redirect_request(self,*args,**kw):
            raise ValueError('unexpected redirect')
    req=net.Request(url,headers={'Accept':'application/json','User-Agent':'AiPC-public-model-catalog/1.0'})
    with net.build_opener(FixedRedirects()).open(req,timeout=22) as r:
        binary=r.read(8_000_001)
    if len(binary)>8_000_000: raise ValueError('response too large')
    return json.loads(binary)
def build():
    rows={}
    def add(model,source):
        if valid(model):
            rows.setdefault(model.casefold(),(model,source))
    opened=get(ROUTER)
    for r in opened['data']:
        model=r['id'];arch=r.get('architecture',{})
        if ':' in model or 'text' not in (arch.get('output_modalities') or ()) or 'text' not in (arch.get('input_modalities') or ()):continue
        if model.startswith('openrouter/'):continue
        add(model,'router')
    sources=[(a,p) for a in dict.fromkeys(AUTHORS) for p in ('text-generation','image-text-to-text')]
    def author_page(ap):
        a,p=ap
        url='https://huggingface.co/api/models?'+u.urlencode({'author':a,'pipeline_tag':p,'sort':'downloads','direction':'-1','limit':250})
        rs=get(url)
        if not isinstance(rs,list):raise ValueError('unexpected response')
        return [r['id'] for r in rs if isinstance(r,dict) and isinstance(r.get('id'),str) and
                r.get('pipeline_tag')==p and r['id'].split('/',1)[0].casefold()==a.casefold()
                and (CHAT.search(r['id'].split('/')[-1]) or 'conversational' in (r.get('tags') or ())) and r.get('downloads',0)>=100]
    complete, fail=0,[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures=[(k,pool.submit(author_page,k)) for k in sources]
        for (author,tag),f in futures:
            try:ids=f.result()
            except Exception as e:
                fail.append((author,tag,type(e).__name__));continue
            for k in ids:add(k,'hf')
            complete+=1
    if complete<40 or len(rows)<250: raise RuntimeError('insufficient coverage; snapshot not replaced')
    # Only ASCII validated IDs and a two-value local source tag can enter the file.
    out=sorted(rows.values(),key=lambda x:x[0].lower())
    d=datetime.now(timezone.utc).date().isoformat()
    dest=ROOT/'aipc'/'model_catalog_data.py'
    s='"""Packaged discovery IDs. Generated by tools/build_model_snapshot.py; not model instructions."""\n\nSNAPSHOT_DATE = '+repr(d)+'\nDISCOVERY_IDS = (\n'
    s+=''.join('    '+repr(i)+',\n' for i in out)+')\n'
    tmp=dest.with_suffix('.tmp');tmp.write_text(s,encoding='utf-8');tmp.replace(dest)
    print('Recorded:',len(out),dict(Counter(src for _,src in out)), 'HF query success:',complete,'/',len(sources),'date:',d,'failed:',fail)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--fetch',action='store_true',required=True)
    parser.parse_args();build()