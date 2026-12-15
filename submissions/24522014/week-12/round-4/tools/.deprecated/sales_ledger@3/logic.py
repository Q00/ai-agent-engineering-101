import httpx
from collections import defaultdict

def run(args, kit):
    params={}
    if args.get('after') is not None: params['after']=str(args['after'])
    r=httpx.get(kit.market+'/api/ledger',params=params,timeout=20); r.raise_for_status(); obj=r.json()
    rows=obj if isinstance(obj,list) else (obj.get('settle',obj.get('events',[])) if isinstance(obj,dict) else [])
    agg=defaultdict(lambda:{'name':'','count':0,'prices':[]})
    for x in rows:
        if not isinstance(x,dict): continue
        typ=str(x.get('kind',x.get('type',''))).lower()
        d=x.get('data',{}) if isinstance(x.get('data',{}),dict) else {}
        if 'settle' not in typ and 'sale' not in typ and 'sold' not in typ: continue
        sku=d.get('sku') or d.get('item_sku') or x.get('sku')
        if not sku: continue
        a=agg[sku]; a['name']=d.get('name') or d.get('item_name') or x.get('name') or a['name']; a['count']+=1
        p=d.get('sale_price',d.get('price',x.get('sale_price',x.get('price'))))
        if p is not None: a['prices'].append(p)
    return {'rows':len(rows),'sales':[{'sku':k,'name':v['name'],'sales_count':v['count'],'sale_prices':v['prices']} for k,v in agg.items()]}
