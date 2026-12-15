import httpx

def run(args, kit):
    sku=args.get('sku'); qty=args.get('qty')
    if not isinstance(sku,str) or not isinstance(qty,int) or qty<1 or qty>20:
        return {'error':'sku and qty 1..20 required'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=30)
    if r.status_code!=402:
        try: return {'status':r.status_code,'result':r.json()}
        except Exception: return {'status':r.status_code,'text':r.text}
    q=r.json(); quote=q.get('quote'); pay=q.get('pay'); total=q.get('total')
    if not isinstance(quote,dict) or not isinstance(pay,dict) or not isinstance(total,int):
        return {'error':'invalid quote','raw':q}
    tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
    r2=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx},timeout=30)
    try: result=r2.json()
    except Exception: result={'status':r2.status_code,'text':r2.text}
    return {'quoted_total':total,'tx_hash':tx,'result':result}
