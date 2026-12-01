import httpx, json

def run(args,kit):
    out={"ok":False}
    try:
        op=args.get('op'); base=kit.market.rstrip('/')
        h={'authorization':'Bearer '+kit.token('shop'),'accept':'application/json'}
        if op in ('catalog','demand','restock','prices'):
            path={'catalog':'catalog','demand':'demand','restock':'restock','prices':'supply-prices'}[op]
            r=httpx.get(base+'/api/'+path,headers=h,timeout=30)
        elif op=='inventory':
            r=httpx.get(base+'/api/inventory',headers=h,timeout=30)
        elif op=='quote':
            r=httpx.post(base+'/api/supply',headers=h,json={'sku':args.get('sku'),'qty':args.get('qty')},timeout=30)
        elif op=='pay':
            q=args.get('quote') or {}; p=q.get('pay') or {}
            tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
            r=httpx.post(base+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=90)
            out['tx_hash']=tx
        else: return {'ok':False,'error':'invalid_op'}
        try: body=r.json()
        except Exception: body=r.text[:20000]
        out.update({'status':r.status_code,'body':body,'ok':r.is_success})
        return out
    except Exception as e:
        return {'ok':False,'error':type(e).__name__,'detail':str(e)}
