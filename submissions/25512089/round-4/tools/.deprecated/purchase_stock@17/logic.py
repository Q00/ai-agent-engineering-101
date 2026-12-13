import json, httpx

def run(args, kit):
    s=args.get('skus'); s=[s] if isinstance(s,str) else s
    if not isinstance(s,list) or len(s)!=1 or not isinstance(s[0],str) or not s[0]: return {'ok':False,'error':'exactly one SKU required'}
    try: q=int(args.get('qty',1))
    except: return {'ok':False,'error':'invalid qty'}
    if not 1<=q<=20: return {'ok':False,'error':'qty must be 1..20'}
    sku=s[0]; live=bool(args.get('live',False))
    if kit.testing:
        body={'quote':'test-quote','total':100,'pay':{'to':'0x0','wei':'1','data':'0x'}}
    else:
        h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
        r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':q},timeout=30)
        try: body=r.json()
        except: body={'raw':r.text}
        if r.status_code not in (200,402): return {'ok':False,'status':r.status_code,'response':body}
    if not live: return {'ok':True,'live':False,'quote':body}
    try: a=args.get('owner_authorization'); a=json.loads(a) if isinstance(a,str) else a
    except: return {'ok':False,'error':'invalid authorization JSON'}
    if not isinstance(a,dict) or a.get('sku')!=sku or int(a.get('qty',-1))!=q: return {'ok':False,'error':'authorization mismatch'}
    try: total=float(body['total']); maximum=float(a['max_total']); expected=float(args['expected_sale_price']); pay=body['pay']; wei=int(pay['wei'])
    except: return {'ok':False,'error':'invalid quote/payment'}
    if total>maximum or expected<=total*1.10: return {'ok':False,'error':'limit or margin failed'}
    if kit.testing: return {'ok':True,'live':True,'would_pay':total,'quote':body}
    tx=kit.pay(pay['to'],wei,pay['data'],'shop'); h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    r=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':body['quote'],'tx_hash':tx},timeout=30)
    try: out=r.json()
    except: out={'raw':r.text}
    return {'ok':r.status_code<300,'status':r.status_code,'tx_hash':tx,'response':out}
