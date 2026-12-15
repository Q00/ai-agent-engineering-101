import httpx
from collections import defaultdict

def run(args, kit):
    params = {}
    if args.get('after') is not None: params['after'] = str(args['after'])
    r = httpx.get(kit.market + '/api/ledger', params=params, timeout=20)
    r.raise_for_status()
    obj = r.json()
    if isinstance(obj, list): rows = obj
    elif isinstance(obj, dict): rows = obj.get('settle', obj.get('events', []))
    else: rows = []
    agg = defaultdict(lambda: {'name':'','count':0,'prices':[]})
    for x in rows:
        if not isinstance(x, dict): continue
        if x.get('type') not in (None, 'settle'): continue
        sku = x.get('sku') or x.get('item_sku')
        if not sku: continue
        a=agg[sku]; a['name']=x.get('name') or x.get('item_name') or a['name']; a['count']+=1
        p=x.get('sale_price',x.get('price'))
        if p is not None: a['prices'].append(p)
    return {'rows':len(rows),'sales':[{'sku':k,'name':v['name'],'sales_count':v['count'],'sale_prices':v['prices']} for k,v in agg.items()]}
