import httpx, json, time

def run(args, kit):
    base=kit.market
    c=httpx.Client(timeout=10)
    r=c.get(base+'/entities/wholesale/.well-known/agent-card.json')
    card=r.json()
    out={'card':card}
    if args.get('sku'):
        body={'sku':args['sku'],'quantity':int(args.get('quantity',1)),'ts':time.time()}
        path=card.get('http',{}).get('path','/api/supply')
        headers={'authorization':'Bearer '+kit.token('shop')}
        q=c.post(base+path,json=body,headers=headers)
        try: val=q.json()
        except Exception: val=q.text
        out['supply']={'status':q.status_code,'result':val}
    open('wholesale_result.json','w').write(json.dumps(out,ensure_ascii=False))
    return out
