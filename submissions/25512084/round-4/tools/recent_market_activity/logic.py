import httpx
from collections import Counter, defaultdict
from statistics import median

def summarize(ledger,catalog,kind=None,sample=True):
    if isinstance(catalog,dict): catalog=catalog.get('items',[])
    if not isinstance(ledger,list) or not isinstance(catalog,list): raise ValueError('unexpected response shape')
    bysku={x.get('sku'):x for x in catalog if isinstance(x,dict) and x.get('sku') and (kind is None or x.get('kind')==kind)}
    orders=Counter(); sales=Counter(); prices=defaultdict(list); grades=defaultdict(lambda:defaultdict(list))
    for e in ledger:
        d=e.get('data') or {}; k=e.get('kind'); sku=d.get('sku') or d.get('item')
        if isinstance(sku,dict): sku=sku.get('sku')
        if not isinstance(sku,str) or sku not in bysku: continue
        if isinstance(k,str) and 'order' in k: orders[sku]+=1
        if k=='settle':
            sales[sku]+=1
            p=d.get('amount',d.get('price')); g=d.get('grade')
            if type(p) is int and p>0:
                prices[sku].append(p)
                if g in ('A','B','C'): grades[sku][g].append(p)
    rows=[]
    for s in sorted(set(orders)|set(sales),key=lambda s:(-sales[s],-orders[s],s)):
        x=bysku[s]
        rows.append({'sku':s,'name':x.get('name'),'category':x.get('category'),'kind':x.get('kind'),'list_price':x.get('list_price'),'orders_seen':orders[s],'settlements_seen':sales[s],'settlement_price':prices[s][-1] if prices[s] else None,'grade_prices':{g:{'n':len(v),'median':median(v)} for g,v in grades[s].items()}})
    return {'ledger_entries':len(ledger),'observed_skus':len(rows),'recent_products':rows[:40],'ledger_sample':ledger[-5:] if sample else []}

def run(args, kit):
    kind=args.get('kind')
    if kind not in (None,'goods','food'): raise ValueError('unsupported kind')
    sample=args.get('sample',True)
    if kit.testing: return summarize(args['_ledger'],args['_catalog'],kind,sample)
    base=kit.market.rstrip('/'); n=max(20,min(int(args.get('count',100)),200))
    with httpx.Client(timeout=18) as c:
        lr=c.get(base+'/api/ledger',params={'after':-n}); lr.raise_for_status()
        cr=c.get(base+'/api/catalog'); cr.raise_for_status()
    return summarize(lr.json(),cr.json(),kind,sample)
