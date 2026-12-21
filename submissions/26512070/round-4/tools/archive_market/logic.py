import json,time,os,httpx

def run(args,kit):
    os.makedirs('data',exist_ok=True)
    cursor=0
    if os.path.exists('data/ledger.jsonl'):
        with open('data/ledger.jsonl',encoding='utf-8') as f:
            for line in f:
                try: cursor=max(cursor,int(json.loads(line)['seq']))
                except (ValueError,KeyError,TypeError): pass
    if 'after' in args: cursor=int(args['after'])
    start=cursor; pages=0; count=0; complete=False; error=None; snapshots=[]
    deadline=time.monotonic()+150
    with httpx.Client(base_url=kit.market,timeout=15) as c:
        for p in ['/api/village','/api/agents','/api/talks','/api/forum','/api/board']:
            try:
                r=c.get(p); snapshots.append({'path':p,'status':r.status_code,'body':r.json()})
            except Exception as e: snapshots.append({'path':p,'error':str(e)})
        with open('data/market_archive.jsonl','a',encoding='utf-8') as f:
            f.write(json.dumps({'ts':time.time(),'result':snapshots},ensure_ascii=False)+'\n')
        while pages<max(1,min(int(args.get('max_pages',500)),500)) and time.monotonic()<deadline:
            try:
                r=c.get('/api/ledger',params={'after':cursor}); r.raise_for_status(); rows=r.json()
                if not isinstance(rows,list): raise ValueError('ledger response is not a list')
                if not rows: complete=True; break
                prev=cursor
                with open('data/ledger.jsonl','a',encoding='utf-8') as f:
                    for row in rows:
                        seq=int(row['seq'])
                        if seq<=cursor: raise ValueError('non-increasing seq')
                        f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n'); cursor=seq; count+=1
                pages+=1
                if cursor==prev: raise ValueError('cursor did not advance')
            except Exception as e:
                error=str(e); break
    return {'start':start,'last_seq':cursor,'pages':pages,'count':count,'complete':complete,'error':error,'snapshots':[{'path':x['path'],'status':x.get('status'),'error':x.get('error')} for x in snapshots]}
