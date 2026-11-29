import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/catalog',timeout=25); r.raise_for_status(); data=r.json(); rows=data if isinstance(data,list) else data.get('items',data.get('catalog',[])); q=args.get('query','계란'); return {'items':[x for x in rows if q in str(x)]}
