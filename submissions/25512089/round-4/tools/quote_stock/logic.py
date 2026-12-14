import httpx

def run(args, kit):
    skus=args.get('skus') or ['G159be1f8','G08f8a849','Gab7c8b3d']
    if not isinstance(skus,list) or not skus or any(not isinstance(x,str) or not x for x in skus):
        return {'error':'skus must be a non-empty list of strings'}
    h={'authorization':'Bearer '+kit.token('shop'),'accept':'application/json','content-type':'application/json'}
    with httpx.Client(base_url=kit.market,timeout=20) as c:
        rw=c.get('/api/restock',headers=h)
        try: rj=rw.json()
        except Exception: rj={'raw':rw.text}
        if rw.status_code>=400:
            return {'restock_status':rw.status_code,'restock':rj,'quotes':[]}
        opened=rj.get('open',False)
        if not opened:
            return {'restock_status':rw.status_code,'restock':rj,'quotes':[]}
        quotes=[]
        for sku in skus:
            q=c.post('/api/supply',json={'sku':sku,'qty':1},headers=h)
            try: body=q.json()
            except Exception: body={'raw':q.text}
            quotes.append({'sku':sku,'status':q.status_code,'quote':body,'valid':q.status_code==402})
        return {'restock_status':rw.status_code,'restock':rj,'quotes':quotes}
