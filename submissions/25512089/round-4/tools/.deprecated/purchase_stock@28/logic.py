import json
import httpx

def run(args,kit):
    skus=args.get('skus'); qty=args.get('qty')
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0]: return {'ok':False,'error':'exactly one SKU required'}
    if not isinstance(qty,int) or isinstance(qty,bool) or qty<1 or qty>20: return {'ok':False,'error':'qty must be 1..20'}
    sku=skus[0]; h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    with httpx.Client(timeout=60) as c: r=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
    try: q=r.json()
    except Exception: q={'raw':r.text}
    if not args.get('live',False): return {'ok':True,'mode':'quote','status':r.status_code,'quote':q}
    a=args.get('owner_authorization')
    if isinstance(a,str):
        try: a=json.loads(a)
        except Exception: return {'ok':False,'error':'invalid authorization JSON'}
    if not isinstance(a,dict) or a.get('approved') is not True or a.get('sku')!=sku or a.get('qty')!=qty: return {'ok':False,'error':'matching owner approval required','quote':q}
    total=q.get('total'); limit=a.get('max_total'); sale=args.get('expected_sale_price')
    if not isinstance(total,(int,float)) or isinstance(total,bool) or not isinstance(limit,(int,float)) or isinstance(limit,bool) or total>limit: return {'ok':False,'error':'invalid or excessive total','quote':q}
    if not isinstance(sale,(int,float)) or isinstance(sale,bool) or sale<=total*1.10: return {'ok':False,'error':'sale price must exceed cost by 10%','total':total}
    p=q.get('pay')
    if not isinstance(p,dict) or not all(k in p for k in ('to','wei','data')): return {'ok':False,'error':'payment fields missing'}
    tx='0x'+'0'*64 if kit.testing else kit.pay(p['to'],int(p['wei']),p['data'],'shop')
    with httpx.Client(timeout=60) as c: f=c.post(kit.market+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx})
    try: result=f.json()
    except Exception: result={'raw':f.text}
    return {'ok':f.is_success,'mode':'purchase','total':total,'tx_hash':tx,'result':result}
