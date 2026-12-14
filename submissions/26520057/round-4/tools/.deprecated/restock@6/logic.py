import httpx, time

def run(args, kit):
    base=kit.market
    skus=args.get('skus',[])
    qty=int(args.get('qty',2))
    budget=int(args.get('budget',4500000))
    max_items=int(args.get('max_items',30))
    max_ratio=float(args.get('max_ratio',0.92))
    tok=kit.token('shop')
    h={'authorization':'Bearer '+tok}
    def get(path):
        r=httpx.get(base+path,headers=h,timeout=20); return r.json()
    def post(path,obj):
        r=httpx.post(base+path,headers={**h,'content-type':'application/json'},json=obj,timeout=30); return r
    win=get('/api/restock')
    if not win.get('open'):
        return {'open':False,'window':win,'bought':[]}
    cat=get('/api/catalog')
    bought=[]; spent=0
    priority=[]
    by={x.get('sku'):x for x in cat.get('items',cat if isinstance(cat,list) else [])}
    for sku in skus:
        if sku in by: priority.append((sku,qty))
    candidates=priority[:]
    for x in (cat.get('items',cat if isinstance(cat,list) else [])):
        sku=x.get('sku')
        if sku not in skus and len(candidates)<max_items:
            life=x.get('shelf_life_hours',x.get('shelf_hours',9999))
            if life is not None and float(life)<720: continue
            candidates.append((sku,1))
    for sku,q in candidates[:max_items]:
        if spent>=budget: break
        r=post('/api/supply',{'sku':sku,'qty':q})
        if r.status_code!=402: continue
        try: data=r.json()
        except: continue
        quote=data.get('quote'); pay=data.get('pay',{})
        total=int(data.get('total',quote.get('total',0) if isinstance(quote,dict) else 0))
        if total<=0 or spent+total>budget: continue
        if not sku in skus:
            item=by.get(sku,{})
            lp=item.get('list_price',item.get('price',0))
            if lp and total>float(lp)*max_ratio: continue
        tx=kit.pay(pay.get('to'),int(pay.get('wei',0)),pay.get('data','0x'),'shop')
        rr=post('/api/supply',{'quote':quote,'tx_hash':tx})
        if rr.status_code in (200,201):
            bought.append({'sku':sku,'qty':q,'total':total,'result':rr.json()}); spent+=total
        time.sleep(10)
    return {'open':True,'window':win,'spent':spent,'bought':bought}
