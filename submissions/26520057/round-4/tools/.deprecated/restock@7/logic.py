import httpx

def unwrap(v):
    if isinstance(v,dict) and 'result' in v:
        return v['result']
    return v

def run(args, kit):
    base=kit.market
    skus=args.get('skus',[]); qty=int(args.get('qty',2)); budget=int(args.get('budget',4000000)); max_items=int(args.get('max_items',30))
    tok=kit.token('shop'); headers={'authorization':'Bearer '+tok}
    def get(path):
        return unwrap(httpx.get(base+path,headers=headers,timeout=20).json())
    w=get('/api/restock')
    if not isinstance(w,dict) or not w.get('open'):
        return {'open':False,'window':w,'bought':[]}
    raw=get('/api/catalog')
    if isinstance(raw,dict): items=raw.get('items',[])
    elif isinstance(raw,list): items=raw
    else: items=[]
    items=[x for x in items if isinstance(x,dict) and x.get('sku')]
    by={x['sku']:x for x in items}; order=[s for s in skus if s in by]
    order += [x['sku'] for x in items if x['sku'] not in order]
    bought=[]; spent=0
    for sku in order[:max_items]:
        q=qty if sku in skus else 1
        if spent>=budget: break
        r=httpx.post(base+'/api/supply',headers=headers,json={'sku':sku,'qty':q},timeout=20)
        if r.status_code!=402: continue
        obj=unwrap(r.json())
        if not isinstance(obj,dict): continue
        quote=obj.get('quote'); pay=obj.get('pay') or {}; total=int(obj.get('total') or 0)
        if not quote or total<=0 or spent+total>budget: continue
        tx=kit.pay(pay.get('to'),int(pay.get('wei',0)),pay.get('data','0x'),'shop')
        rr=httpx.post(base+'/api/supply',headers=headers,json={'quote':quote,'tx_hash':tx},timeout=30)
        if rr.status_code<300:
            bought.append({'sku':sku,'qty':q,'total':total}); spent+=total
    return {'open':True,'spent':spent,'bought':bought}
