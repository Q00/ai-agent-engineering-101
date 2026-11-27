import httpx

def run(args, kit):
    names=args.get('names',[])
    r=httpx.get(kit.market+'/api/catalog', timeout=15)
    r.raise_for_status()
    data=r.json()
    items=data if isinstance(data,list) else data.get('items',data.get('catalog',[]))
    out=[]
    for x in items:
        s=' '.join(str(x.get(k,'')) for k in ('name','category')).lower()
        if not names or any(str(n).lower() in s for n in names):
            out.append({k:x.get(k) for k in ('sku','name','category','kind','list_price','shelf_hours')})
    return {'items':out,'count':len(out)}
