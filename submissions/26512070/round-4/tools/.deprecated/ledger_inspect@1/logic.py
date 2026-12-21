import json,collections,time,os

def run(args,kit):
    counts=collections.Counter(); skus=collections.Counter(); shops=collections.Counter(); samples={}; missing=[]; dup=[]; prev=0; n=0; invalid=0
    with open('data/ledger.jsonl',encoding='utf-8') as f:
        for line in f:
            try:
                r=json.loads(line); seq=int(r['seq']); n+=1
                if seq<=prev: dup.append(seq)
                elif seq>prev+1: missing.append([prev+1,seq-1])
                prev=max(prev,seq)
                typ=str(r.get('type',r.get('kind',r.get('event','unknown')))); counts[typ]+=1
                if typ not in samples: samples[typ]=r
                for obj in (r,r.get('data') or {},r.get('payload') or {}):
                    if isinstance(obj,dict):
                        if obj.get('sku'): skus[str(obj['sku'])]+=1
                        if obj.get('shop'): shops[str(obj['shop'])]+=1
            except Exception: invalid+=1
    out={'ts':time.time(),'rows':n,'last_seq':prev,'missing_ranges':missing[:100],'missing_count':len(missing),'nonincreasing_count':len(dup),'nonincreasing_samples':dup[:20],'invalid':invalid,'types':counts.most_common(40),'skus':skus.most_common(30),'shops':shops.most_common(20),'samples':samples}
    os.makedirs('data',exist_ok=True)
    with open('data/ledger_analysis.json','w',encoding='utf-8') as f: json.dump(out,f,ensure_ascii=False,default=str)
    return out
