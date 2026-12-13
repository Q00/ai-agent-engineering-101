import json, httpx

def run(args, kit):
    skus=args.get('skus'); qty=args.get('qty'); live=bool(args.get('live',False))
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0]: return {'ok':False,'error':'skus must contain exactly one SKU'}
    if not isinstance(qty,int) or isinstance(qty,bool) or qty<1 or qty>20: return {'ok':False,'error':'qty must be integer 1..20'}
    sku=skus[0]; headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}; url=kit.market+'/api/supply'
    with httpx.Client(timeout=10 if kit.testing else 30) as c: r=c.post(url,headers=headers,json={'sku':sku,'qty':qty})
    try: body=r.json()
    except Exception: body={'raw':r.text}
    if r.status_code not in (200,402): return {'ok':False,'status':r.status_code,'body':body}
    if not live: return {'ok':True,'live':False,'status':r.status_code,'quote':body}
    auth=args.get('owner_authorization')
    try: a=json.loads(auth) if isinstance(auth,str) else auth
    except Exception: return {'ok':False,'error':'invalid owner_authorization JSON'}
    if not isinstance(a,dict) or a.get('approved') is not True or a.get('sku')!=sku or a.get('qty')!=qty: return {'ok':False,'error':'owner authorization mismatch'}
    try:
        max_total=int(a['max_total']); sale=int(args['expected_sale_price']); total=int(body['total']); pay=body['pay']; to=pay['to']; wei=int(pay['wei']); data=pay['data']
    except Exception: return {'ok':False,'error':'quote/payment or price fields invalid'}
    if total>max_total or sale*qty<=total*11//10: return {'ok':False,'error':'max_total or 10% margin condition failed','total':total}
    tx=kit.pay(to,wei,data,role='shop')
    if not isinstance(tx,str) or not tx.startswith('0x') or len(tx)<10: return {'ok':False,'error':'payment failed','tx_hash':tx}
    with httpx.Client(timeout=10 if kit.testing else 30) as c: q=c.post(url,headers=headers,json={'quote':body.get('quote'),'tx_hash':tx})
    try: result=q.json()
    except Exception: result={'raw':q.text}
    return {'ok':q.status_code<300,'live':True,'status':q.status_code,'total':total,'tx_hash':tx,'result':result}