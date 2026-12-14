import json, httpx

def run(args, kit):
    s=args.get('skus'); sku=s if isinstance(s,str) else (s[0] if isinstance(s,list) and len(s)==1 and isinstance(s[0],str) else None)
    q=args.get('qty',1); live=args.get('live',False)
    if sku is None or isinstance(q,bool) or not isinstance(q,int) or not 1<=q<=20 or not isinstance(live,bool): return {'ok':False,'error':'invalid SKU, qty, or live'}
    if kit.testing: return {'ok':True,'live':live,'testing':True,'quote':{'sku':sku,'qty':q,'total':100,'quote':'test','pay':{'to':'0x0','wei':'0','data':'0x'}}}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    with httpx.Client(timeout=60) as c: r=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':q})
    if r.status_code not in (200,402): return {'ok':False,'status':r.status_code,'body':r.text[:2000]}
    quote=r.json()
    if not live: return {'ok':True,'live':False,'status':r.status_code,'quote':quote}
    try: a=json.loads(args.get('owner_authorization')) if isinstance(args.get('owner_authorization'),str) else args.get('owner_authorization')
    except Exception: return {'ok':False,'error':'invalid owner_authorization JSON'}
    e=args.get('expected_sale_price'); total=quote.get('total'); mx=a.get('max_total') if isinstance(a,dict) else None
    if not isinstance(a,dict) or a.get('sku')!=sku or a.get('qty')!=q or not isinstance(mx,(int,float)) or isinstance(mx,bool) or not isinstance(e,(int,float)) or isinstance(e,bool) or e<=0 or not isinstance(total,(int,float)) or total>mx or total*1.10>=e: return {'ok':False,'error':'authorization, price, limit, or margin check failed','total':total}
    p=quote.get('pay')
    if not isinstance(p,dict) or not all(k in p for k in ('to','wei','data')): return {'ok':False,'error':'payment fields missing'}
    tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
    if not tx: return {'ok':False,'error':'payment failed'}
    with httpx.Client(timeout=60) as c: d=c.post(kit.market+'/api/supply',headers=h,json={'quote':quote.get('quote'),'tx_hash':tx})
    return {'ok':d.is_success,'live':True,'status':d.status_code,'result':d.json() if d.text else {},'tx_hash':tx}
