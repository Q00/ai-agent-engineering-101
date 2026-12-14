import json,httpx

def run(args,kit):
    skus=args.get('skus'); qty=args.get('qty'); live=args.get('live',False)
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0] or not isinstance(qty,int) or isinstance(qty,bool) or qty<1 or qty>20 or not isinstance(live,bool):
        return {'ok':False,'error':'invalid sku, qty, or live'}
    headers={'authorization':'Bearer '+kit.token('shop')}
    sku=skus[0]
    if not live:
        if kit.testing: return {'ok':True,'mode':'quote','status':402,'json':{}}
        r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=headers,timeout=20)
        try: body=r.json()
        except Exception: body={}
        return {'ok':True,'mode':'quote','status':r.status_code,'json':body}
    try: auth=json.loads(args.get('owner_authorization',''))
    except Exception: auth={}
    cap=auth.get('max_total'); sale=args.get('expected_sale_price')
    if auth.get('approved') is not True or (auth.get('sku') is not None and auth.get('sku')!=sku) or (auth.get('qty') is not None and auth.get('qty')!=qty) or isinstance(cap,bool) or not isinstance(cap,(int,float)) or isinstance(sale,bool) or not isinstance(sale,(int,float)):
        return {'ok':False,'error':'approval, cap, and sale required'}
    if kit.testing: return {'ok':True,'mode':'validated'}
    r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=headers,timeout=20)
    try: quote=r.json()
    except Exception: return {'ok':False,'error':'invalid quote'}
    total=quote.get('total'); pay=quote.get('pay')
    if r.status_code!=402 or isinstance(total,bool) or not isinstance(total,(int,float)) or total>cap or sale<=total*1.10 or not isinstance(pay,dict) or not isinstance(pay.get('to'),str) or not isinstance(pay.get('wei'),(str,int)) or not isinstance(pay.get('data'),str):
        return {'ok':False,'error':'quote validation failed','quote':quote}
    try: tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
    except Exception as e: return {'ok':False,'error':'payment failed','detail':str(e)}
    z=httpx.post(kit.market+'/api/supply',json={'quote':quote.get('quote'),'tx_hash':tx},headers=headers,timeout=20)
    try: result=z.json()
    except Exception: result={}
    return {'ok':z.status_code<300,'mode':'purchased','status':z.status_code,'tx_hash':tx,'json':result}
