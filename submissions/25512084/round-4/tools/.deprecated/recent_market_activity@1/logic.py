import httpx
from collections import Counter

def run(args, kit):
    base=kit.market.rstrip('/')
    n=max(20,min(int(args.get('count',100)),200))
    with httpx.Client(timeout=20) as c:
        lr=c.get(base+'/api/ledger',params={'after':-n})
        lr.raise_for_status()
        ledger=lr.json()
        cr=c.get(base+'/api/catalog'); cr.raise_for_status(); raw=cr.json()
    catalog=raw if isinstance(raw,list) else raw.get('items',[])
    bysku={x.get('sku'):x for x in catalog if isinstance(x,dict)}
    orders=Counter(); sales=Counter(); prices={}
    for e in ledger if isinstance(ledger,list) else []:
        d=e.get('data') or {}
        kind=str(e.get('kind','')).lower()
        sku=d.get('sku') or d.get('item')
        if isinstance(sku,str) and sku in bysku:
            if 'order' in kind: orders[sku]+=1
            if any(x in kind for x in ('settle','sale','deal')):
                sales[sku]+=1
                p=d.get('price')
                if p is not None: prices[sku]=p
        if isinstance(d.get('item'),dict):
            x=d['item']; s=x.get('sku')
            if s in bysku and 'order' in kind: orders[s]+=1
    observed=set(orders)|set(sales)
    rows=[]
    for s in observed:
        x=bysku[s]
        rows.append({'sku':s,'name':x.get('name'),'category':x.get('category'),'kind':x.get('kind'),'list_price':x.get('list_price'),'orders_seen':orders[s],'settlements_seen':sales[s],'settlement_price':prices.get(s)})
    rows.sort(key=lambda x:(-x['settlements_seen'],-x['orders_seen']))
    return {'ledger_entries':len(ledger) if isinstance(ledger,list) else None,'observed_skus':len(rows),'recent_products':rows[:40],'ledger_sample':ledger[-5:] if isinstance(ledger,list) else []}
