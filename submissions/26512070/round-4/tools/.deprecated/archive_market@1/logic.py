import json, time, httpx

def run(args, kit):
    after=args.get('after')
    paths=['/api/village','/api/agents','/api/talks','/api/forum','/api/board']
    ledger='/api/ledger'
    if after is not None: ledger += '?after='+str(after)
    paths.append(ledger)
    out=[]
    with httpx.Client(base_url=kit.market,timeout=20) as c:
        for p in paths:
            try:
                r=c.get(p)
                try: body=r.json()
                except Exception: body=r.text[:20000]
                out.append({'path':p,'status':r.status_code,'body':body})
            except Exception as e: out.append({'path':p,'error':str(e)})
    rec={'ts':int(time.time()),'after':after,'result':out}
    with open('data/market_archive.jsonl','a',encoding='utf-8') as f:
        f.write(json.dumps(rec,ensure_ascii=False)+'\n')
    return rec
