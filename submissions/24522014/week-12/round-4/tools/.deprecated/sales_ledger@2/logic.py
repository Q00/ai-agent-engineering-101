import httpx
from collections import defaultdict

def run(args, kit):
    params={}
    if args.get('after') is not None: params['after']=str(args['after'])
    r=httpx.get(kit.market+'/api/ledger',params=params,timeout=20); r.raise_for_status(); obj=r.json()
    rows=obj if isinstance(obj,list) else (obj.get('settle',obj.get('events',[])) if isinstance(obj,dict) else [])
    agg=defaultdict(lambda:{'name':'','count':0,'prices':[]})
    samples=[]
    for x in rows:
        if not isinstance(x,dict): continue
        if len(samples)<5: samples.append(x)
        typ=str(x.get('type',x.get('event',''))).lower()
        if typ and not any(s in typ for s in ('settle','sale','sold')): continue
        sku=x.get('sku') or x.get('item_sku') or x.get('product_sku')
        if not sku: continue
        a=agg[sku]; a['name']=x.get('name') or x.get('item_name') or x.get('product_name') or a['name']; a['count']+=1
        p=x.get('sale_price',x.get('price',x.get('amount')))
        if p is not None: a['prices'].append(p)
    return {'rows':len(rows),'sales':[{'sku':k,'name':v['name'],'sales_count':v['count'],'sale_prices':v['prices']} for k,v in agg.items()],'sample':samples}
