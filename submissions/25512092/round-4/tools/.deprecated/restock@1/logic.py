import httpx, json, time

def run(args, kit):
    base=kit.market
    h={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(base+'/api/inventory',headers=h,timeout=20).json()
    cat=httpx.get(base+'/api/catalog',timeout=20).json()
    dem=httpx.get(base+'/api/demand',timeout=20).json()
    win=httpx.get(base+'/api/restock',timeout=20).json()
    if not win.get('open'):
        return {'ok':False,'reason':'closed','window':win}
    items=cat.get('items',cat.get('skus',cat if isinstance(cat,list) else []))
    if isinstance(items,dict): items=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k} for k,v in items.items()]
    wanted=args.get('sku')
    if wanted: choices=[x for x in items if x.get('sku')==wanted]
    else:
        d=dem.get('demand',dem.get('items',dem if isinstance(dem,list) else []))
        if isinstance(d,dict): d=[dict(v,category=k) if isinstance(v,dict) else {'category':k,'score':v} for k,v in d.items()]
        scores={x.get('category'):x.get('orders',x.get('count',x.get('score',0))) for x in d}
        choices=sorted([x for x in items if x.get('kind')=='food' and x.get('grade','A')!='C'],key=lambda x:(scores.get(x.get('category'),0),-abs(x.get('list_price',0)-3000)),reverse=True)
    if not choices:return {'ok':False,'reason':'no eligible sku'}
    sku=choices[0].get('sku'); qty=max(1,min(3,int(args.get('qty',1))))
    r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=20)
    if r.status_code!=402:return {'ok':False,'status':r.status_code,'body':r.text[:1000]}
    q=r.json(); p=q.get('pay',{})
    tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
    done=httpx.post(base+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx},timeout=30)
    out={'sku':sku,'qty':qty,'quote':q,'result':done.json()}
    with open('restock_log.jsonl','a') as f:f.write(json.dumps(out,ensure_ascii=False)+'\n')
    return out