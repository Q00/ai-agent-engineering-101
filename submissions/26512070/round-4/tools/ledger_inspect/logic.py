import json,collections,time,os

def run(args,kit):
 counts=collections.Counter(); skus=collections.Counter(); shops=collections.Counter(); samples={}; missing=[]; dup=[]; prev=0; n=0; invalid=0; settlements=collections.Counter(); recent=collections.deque(maxlen=30)
 with open('data/ledger.jsonl',encoding='utf-8') as f:
  for line in f:
   try:
    r=json.loads(line); seq=int(r['seq']); n+=1
    if seq<=prev: dup.append(seq)
    elif seq>prev+1: missing.append([prev+1,seq-1])
    prev=max(prev,seq); typ=str(r.get('type',r.get('kind',r.get('event','unknown')))); counts[typ]+=1
    if typ not in samples: samples[typ]=r
    objs=[o for o in (r,r.get('data'),r.get('payload')) if isinstance(o,dict)]
    for o in objs:
     if o.get('sku'): skus[str(o['sku'])]+=1
     if o.get('shop'): shops[str(o['shop'])]+=1
    if typ=='settle':
     sku=next((str(o['sku']) for o in objs if o.get('sku')),None)
     settlements[sku or '(비공개 또는 미확인)']+=1
     recent.append(r)
   except Exception: invalid+=1
 out={'ts':time.time(),'rows':n,'last_seq':prev,'missing_ranges':missing[:100],'missing_count':len(missing),'nonincreasing_count':len(dup),'nonincreasing_samples':dup[:20],'invalid':invalid,'types':counts.most_common(40),'skus_all_events':skus.most_common(30),'settlement_skus':settlements.most_common(40),'recent_settlements':list(recent)[-10:],'shops':shops.most_common(20),'samples':samples}
 os.makedirs('data',exist_ok=True)
 with open('data/ledger_analysis.json','w',encoding='utf-8') as f: json.dump(out,f,ensure_ascii=False,default=str)
 return out
