import httpx

def run(args, kit):
    skus=args.get('skus'); qty=args.get('qty'); live=bool(args.get('live',False))
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0]: return {'ok':False,'error':'invalid skus'}
    if not isinstance(qty,int) or isinstance(qty,bool) or qty<1 or qty>20: return {'ok':False,'error':'invalid qty'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    try:
        r=httpx.post(kit.market+'/api/supply',json={'sku':skus[0],'qty':qty},headers=h,timeout=60)
        q=r.json()
    except Exception as e: return {'ok':False,'error':str(e)}
    if r.status_code!=402: return {'ok':False,'status':r.status_code,'json':q}
    if not live: return {'ok':True,'live':False,'quote':q}
    a=args.get('owner_authorization'); total=q.get('total'); p=q.get('pay'); sale=args.get('expected_sale_price')
    if not isinstance(a,dict) or a.get('approved') is not True: return {'ok':False,'error':'owner authorization required','quote':q}
    if not isinstance(total,(int,float)) or total<=0 or not isinstance(p,dict) or any(not p.get(k) for k in ('to','wei','data')): return {'ok':False,'error':'invalid payment fields','quote':q}
    if a.get('sku') not in (None,skus[0]) or a.get('qty') not in (None,qty) or a.get('max_total') is None or total>a['max_total']: return {'ok':False,'error':'authorization mismatch','quote':q}
    if not isinstance(sale,(int,float)) or sale<=total*1.1: return {'ok':False,'error':'ROI below 10 percent','quote':q}
    tx='0x'+'0'*64 if kit.testing else kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
    if not isinstance(tx,str) or not tx.startswith('0x'): return {'ok':False,'error':'payment failed','quote':q}
    c=httpx.post(kit.market+'/api/supply',json={'quote':q.get('quote'),'tx_hash':tx},headers=h,timeout=60)
    return {'ok':c.status_code<300,'live':True,'status':c.status_code,'result':c.json(),'tx_hash':tx}
