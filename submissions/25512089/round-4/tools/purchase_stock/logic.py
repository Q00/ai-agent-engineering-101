import httpx

def run(args, kit):
    skus=args.get('skus')
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0]:
        return {'ok':False,'error':'exactly one SKU is required'}
    q=args.get('qty',1)
    if isinstance(q,int):
        if q<1 or q>20:return {'ok':False,'error':'qty must be 1..20'}
        n=q
    elif isinstance(q,dict) and skus[0] in q and len(q)==1 and isinstance(q[skus[0]],int) and 1<=q[skus[0]]<=20:n=q[skus[0]]
    else:return {'ok':False,'error':'invalid qty'}
    live=bool(args.get('live',False))
    if live and args.get('owner_authorization') is not True:return {'ok':False,'error':'explicit owner authorization required'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    r=httpx.post(kit.market+'/api/supply',json={'sku':skus[0],'qty':n},headers=h,timeout=30)
    try:b=r.json()
    except Exception:b={'raw':r.text}
    if not live:return {'ok':True,'mode':'quote','status':r.status_code,'response':b}
    total=b.get('total'); p=b.get('pay')
    if not isinstance(total,(int,float)) or not isinstance(p,dict) or not all(k in p for k in ('to','wei','data')):return {'ok':False,'error':'invalid quote','response':b}
    if not isinstance(args.get('max_total'),(int,float)) or total>args['max_total']:return {'ok':False,'error':'max_total exceeded'}
    e=args.get('expected_sale_price'); sale=e.get(skus[0]) if isinstance(e,dict) else e
    if not isinstance(sale,(int,float)) or sale<total*1.1:return {'ok':False,'error':'insufficient margin'}
    tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
    if not b.get('quote'):return {'ok':False,'error':'missing quote','tx_hash':tx}
    c=httpx.post(kit.market+'/api/supply',json={'quote':b['quote'],'tx_hash':tx},headers=h,timeout=30)
    try:o=c.json()
    except Exception:o={'raw':c.text}
    return {'ok':c.status_code<300,'mode':'purchased','tx_hash':tx,'total':total,'response':o}
