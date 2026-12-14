import httpx

def run(args, kit):
    skus=args.get('skus',[]) or []
    qty=int(args.get('qty',2))
    budget=int(args.get('budget',500000))
    max_items=int(args.get('max_items',12))
    ratio=float(args.get('max_ratio',0.92))
    base=kit.market; hdr={'authorization':'Bearer '+kit.token('shop')}
    def get(path):
        return httpx.get(base+path,headers=hdr,timeout=20).json()
    w=get('/api/restock')
    if not w.get('open'): return {'open':False,'restock':w}
    z=get('/api/catalog')
    products=z.get('items',z.get('catalog',z if isinstance(z,list) else []))
    if isinstance(products,dict): products=list(products.values())
    by={str(p.get('sku')):p for p in products if isinstance(p,dict) and p.get('sku')}
    order=[]
    for s in skus:
        if s in by and s not in order: order.append(s)
    for p in products:
        s=p.get('sku')
        if s and s not in order: order.append(s)
    bought=[]; spent=0
    for s in order:
        if len(bought)>=max_items or spent>=budget: break
        q=qty if s in skus else 1
        r=httpx.post(base+'/api/supply',json={'sku':s,'qty':q},headers=hdr,timeout=20)
        if r.status_code!=402: continue
        x=r.json(); quote=x.get('quote',x); total=int(quote.get('total',x.get('total',0)) or 0)
        lp=by[s].get('list_price',0) or 0
        if total<=0 or spent+total>budget or (lp and total>lp*q*ratio): continue
        pay=quote.get('pay',x.get('pay',{}))
        tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),'shop')
        c=httpx.post(base+'/api/supply',json={'quote':quote,'tx_hash':tx},headers=hdr,timeout=30)
        if c.is_success:
            bought.append({'sku':s,'qty':q,'total':total}); spent+=total
    return {'open':True,'bought':bought,'spent':spent,'window':w}
