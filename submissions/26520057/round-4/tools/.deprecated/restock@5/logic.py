import json, time
import httpx

def run(args, kit):
    base=kit.market
    skus=args.get('skus',[])
    qty=int(args.get('qty',2))
    budget=int(args.get('budget',4500000))
    max_items=int(args.get('max_items',30))
    max_ratio=float(args.get('max_ratio',0.92))
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    c=httpx.Client(timeout=20)
    w=c.get(base+'/api/restock').json()
    if not w.get('open'):
        return {'ok':False,'closed':True,'window':w}
    inv=[]; spent=0; bought=[]; errors=[]
    def buy(s,q):
        nonlocal spent
        r=c.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q})
        if r.status_code!=402:
            errors.append({'sku':s,'status':r.status_code,'text':r.text[:300]}); return
        x=r.json(); quote=x.get('quote',x); p=quote.get('pay',{})
        if spent+int(quote.get('total',0))>budget:
            return
        tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        z=c.post(base+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx})
        if z.status_code<300:
            spent+=int(quote.get('total',0)); bought.append({'sku':s,'qty':q,'total':quote.get('total')})
        else: errors.append({'sku':s,'status':z.status_code,'text':z.text[:300]})
    for s in skus:
        if spent>=budget: break
        buy(s,qty)
    try:
        cat=c.get(base+'/api/catalog').json()
        items=cat.get('items',cat if isinstance(cat,list) else [])
        for it in items:
            if len(bought)>=max_items or spent>=budget: break
            s=it.get('sku');
            if not s or s in skus: continue
            listp=int(it.get('price',it.get('list_price',0)) or 0)
            if listp<=0: continue
            # one unit lots; supply endpoint enforces actual quote and budget
            before=spent; buy(s,1)
            if spent-before > int(listp*max_ratio):
                pass
    except Exception as e: errors.append({'catalog':str(e)})
    return {'ok':True,'window':w,'spent':spent,'bought':bought,'errors':errors}
