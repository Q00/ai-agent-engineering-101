import json, httpx, time

def run(args, kit):
    paths=args.get('paths', ['/api/village','/api/agents','/api/ledger','/api/talks'])
    result=[]
    with httpx.Client(base_url=kit.market, timeout=20) as c:
        for path in paths:
            try:
                r=c.get(path)
                try: body=r.json()
                except Exception: body=r.text[:10000]
                result.append({'path':path,'status':r.status_code,'body':body})
            except Exception as e:
                result.append({'path':path,'error':str(e)})
    with open('data/scan.jsonl','a',encoding='utf-8') as f:
        f.write(json.dumps({'ts':int(time.time()),'result':result},ensure_ascii=False)+'\n')
    return result
