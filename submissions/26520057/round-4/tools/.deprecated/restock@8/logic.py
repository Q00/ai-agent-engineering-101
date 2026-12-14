import httpx,json,time

def run(args,kit):
    wanted=[str(x) for x in (args.get('skus') or []) if str(x).lower()!='g000f6cda']
    qty=int(args.get('qty') or 1)
    budget=int(args.get('budget') or 30000)
    if budget>30000: budget=30000
    inv=httpx.get(kit.market+'/api/catalog',timeout=8)
    cat=inv.json() if inv.status_code<300 else {}
    items=cat.get('items',cat.get('products',[])) if isinstance(cat,dict) else []
    by={str(x.get('sku')):x for x in items}
    selected=[]
    for sku in wanted:
        if sku in by: selected.append((sku,qty))
    if not selected:
        selected=[(str(x.get('sku')),1) for x in items if str(x.get('sku','')).lower()!='g000f6cda'][:int(args.get('max_items') or 3)]
    results=[]; spent=0
    for sku,q in selected:
        if sku.lower()=='g000f6cda': continue
        if spent>=budget: break
        r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':q},headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
        if r.status_code==402:
            quote=r.json()
            total=int(quote.get('wei',quote.get('amount',0)))
            if total>30000 or total+spent>budget:
                results.append({'sku':sku,'status':'skipped','reason':'quote_over_30000_or_budget'})
                continue
            tx=kit.pay(quote['to'],total,quote.get('data','0x'),role='shop')
            c=httpx.post(kit.market+'/api/supply',json={'quote':quote,'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
            results.append({'sku':sku,'status':c.status_code,'text':c.text[:300]})
            spent+=total
        else:
            results.append({'sku':sku,'status':r.status_code,'text':r.text[:300]})
    return {'spent':spent,'results':results}
