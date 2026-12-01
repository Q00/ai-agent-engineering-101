import httpx

def req(method,url,**kw):
    try:
        r=httpx.request(method,url,**kw)
        try: body=r.json()
        except Exception: body=r.text[:20000]
        return {'status':r.status_code,'body':body}
    except Exception as e:
        return {'error':type(e).__name__,'detail':str(e)}

def run(args,kit):
    op=args.get('op'); base=kit.market.rstrip('/')
    try: h={'authorization':'Bearer '+kit.token('shop')}
    except Exception as e: return {'error':'auth','detail':str(e)}
    if op in ('catalog','demand','restock','prices'):
        path={'catalog':'catalog','demand':'demand','restock':'restock','prices':'supply-prices'}[op]
        return req('GET',base+'/api/'+path,timeout=20)
    if op=='inventory': return req('GET',base+'/api/inventory',headers=h,timeout=20)
    if op=='quote': return req('POST',base+'/api/supply',headers=h,json={'sku':args.get('sku'),'qty':args.get('qty')},timeout=20)
    if op=='pay':
        q=args.get('quote') or {}; p=q.get('pay') or {}
        try: tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        except Exception as e: return {'error':'payment','detail':str(e)}
        out=req('POST',base+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=60)
        out['tx_hash']=tx; return out
    return {'error':'invalid_op'}
