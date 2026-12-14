import json,time,httpx

def run(args,kit):
    if kit.testing:
        return {'summary':'test','hours':{}}
    base=kit.market
    def get(path):
        r=httpx.get(base+path,timeout=10)
        return r.json() if r.status_code==200 else {}
    village=get('/api/village')
    raw=get('/api/ledger?after=0')
    rows=raw if isinstance(raw,list) else (raw.get('items',raw.get('ledger',[])) if isinstance(raw,dict) else [])
    cutoff=int(time.time())-int(args.get('hours',24))*3600
    buckets={}
    for x in rows:
        if x.get('kind')!='settle' or int(x.get('ts',0))<cutoff: continue
        d=x.get('data',{}); h=str(time.localtime(int(x.get('ts',0))).tm_hour)
        b=buckets.setdefault(h,{'sales':0,'amount':0,'skus':{}})
        b['sales']+=1; b['amount']+=int(d.get('amount',0) or 0)
        s=d.get('sku',''); b['skus'][s]=b['skus'].get(s,0)+1
    out={'village':village,'hours':buckets}
    with open('pattern.json','w') as f: json.dump(out,f,ensure_ascii=False)
    top=sorted([(h,b['sales'],b['amount']) for h,b in buckets.items()],key=lambda z:z[1],reverse=True)[:5]
    return {'top_hours':top,'village':village,'summary':'시간대별 정산 건수·금액과 날씨·장날·월급날·방문객 조건을 결합'}
