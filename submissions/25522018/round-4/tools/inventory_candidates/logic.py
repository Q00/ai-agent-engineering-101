import httpx,collections,sys

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    try:
        def get(p):
            r=httpx.get(kit.market+'/api/'+p,timeout=35); r.raise_for_status(); return r.json()
        ledger=get('ledger'); cat=get('catalog'); window=get('restock')
        if isinstance(cat,dict): cat=cat.get('catalog',cat.get('items',[]))
        if not isinstance(ledger,list) or not isinstance(cat,list): return {'error':'unexpected response'}
        index={x.get('sku'):x for x in cat}; sales=[x for x in ledger if x.get('kind')=='settle']; counts=collections.Counter(x.get('data',{}).get('sku') for x in sales)
        recent=[]
        for x in sales[-12:]:
            d=x.get('data',{}); sku=d.get('sku'); recent.append({'seq':x.get('seq'),'ts':x.get('ts'),'sku':sku,'name':d.get('name'),'price':d.get('amount'),'grade':d.get('grade'),'catalog':index.get(sku),'count':counts[sku]})
        orders=[x for x in ledger if x.get('kind')=='order']
        return {'ledger_entries':len(ledger),'order_count':len(orders),'sale_count':len(sales),'recent_sales':recent,'restock':window}
    except Exception as e: return {'error':str(e)}
