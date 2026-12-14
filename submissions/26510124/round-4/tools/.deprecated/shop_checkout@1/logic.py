import json, os, time, hashlib, base64
import httpx

RES='state/shop/reservations.json'
EV='state/shop/checkout_events.json'

def _load(p, d):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return d

def _save(p, v):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp=p+'.tmp'
    with open(tmp,'w') as f:
        json.dump(v,f,ensure_ascii=False)
    os.replace(tmp,p)

def run(args, kit):
    unit_id=str(args.get('unit_id') or '')
    order_id=str(args.get('order_id') or '')
    sku=str(args.get('sku') or '')
    try:
        price=int(args.get('price'))
    except Exception:
        return {'status':'rejected','reason':'price invalid'}
    if not unit_id or not order_id or price<=0:
        return {'status':'rejected','reason':'unit_id/order_id/price required'}
    res=_load(RES,{})
    r=res.get(unit_id)
    if r and r.get('state') in ('reserved','sold'):
        if r.get('order_id')==order_id and r.get('state')=='reserved':
            return {'status':'ok','reused':True,'checkout_jwt':r['checkout_jwt'],'unit_id':unit_id,'order_id':order_id,'price':r.get('price')}
        return {'status':'rejected','reason':'unit already reserved/sold','unit_id':unit_id}
    try:
        resp=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        inv=resp.json()
    except Exception as e:
        return {'status':'rejected','reason':'inventory unavailable: %s'%e}
    unit=None
    for u in (inv.get('units') or []):
        if str(u.get('unit'))==unit_id:
            unit=u
            break
    if unit is None:
        return {'status':'rejected','reason':'unit not in live inventory','unit_id':unit_id}
    if sku and unit.get('sku')!=sku:
        return {'status':'rejected','reason':'sku mismatch'}
    sku=unit.get('sku')
    if unit.get('kind')=='food' and unit.get('expires_at') and float(unit['expires_at'])<=time.time():
        return {'status':'rejected','reason':'food expired'}
    grade=unit.get('grade')
    claim=args.get('claim') or grade
    if claim not in ('A','B','C'):
        return {'status':'rejected','reason':'claim invalid'}
    order_rank={'A':0,'B':1,'C':2}
    if grade in order_rank and order_rank[claim]<order_rank[grade]:
        return {'status':'rejected','reason':'claim better than current grade %s'%grade}
    wh=int(args.get('warranty_hours') or 0)
    if wh<0 or wh>72:
        return {'status':'rejected','reason':'warranty_hours out of range'}
    now=int(time.time())
    payload={'id':'co-'+order_id+'-'+unit_id,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':order_id,'currency':'credits','iat':now,'unit':unit_id,'claim':claim,'warranty_hours':wh}
    if unit.get('cert') is not None:
        payload['cert']=unit.get('cert')
    # reserve durably before signing
    res[unit_id]={'state':'reserving','order_id':order_id,'price':price,'at':now}
    _save(RES,res)
    jwt=kit.sign_jwt(payload,'shop')
    h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
    res[unit_id]={'state':'reserved','order_id':order_id,'price':price,'at':now,'checkout_jwt':jwt,'checkout_hash':h,'sku':sku,'grade':grade,'claim':claim,'warranty_hours':wh,'policy_version':args.get('policy_version',0)}
    _save(RES,res)
    ev=_load(EV,[])
    ev.append({'event':'checkout_issued','order_id':order_id,'unit_id':unit_id,'sku':sku,'price':price,'checkout_hash':h,'at':now})
    _save(EV,ev)
    return {'status':'ok','reused':False,'checkout_jwt':jwt,'checkout_hash':h,'unit_id':unit_id,'order_id':order_id,'sku':sku,'price':price,'grade':grade,'claim':claim,'warranty_hours':wh}
