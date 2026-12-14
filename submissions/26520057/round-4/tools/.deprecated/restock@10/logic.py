import time,httpx

def run(args,kit):
    b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(b+'/api/restock',timeout=8).json(); now=float(r.get('now') or time.time()); op=float(r.get('opens_at') or 0); cl=float(r.get('closes_at') or 0)
    if not(op<=now<=cl): return {'open':False,'restock':r}
    cat=httpx.get(b+'/api/catalog',timeout=8).json(); by={x['sku']:x for x in cat}
    inv=httpx.get(b+'/api/inventory',headers=h,timeout=8).json().get('units') or []
    have={x.get('sku') for x in inv}
    wanted=[]
    try:
        with open('logs/wanted.jsonl') as f:
            import json
            for line in f:
                x=json.loads(line); s=x.get('sku')
                if s and s not in wanted: wanted.append(s)
    except Exception: pass
    staples=['G42d033fd','G00b8acf0','G1f5bc355','G0467ce40','Gab7c8b3d','G045659e8','G36ca7485','G02f9f99','Gdd41552','G35745411']
    order=[]
    for s in (args.get('skus') or [])+wanted+staples:
        if s not in order and s in by and s not in have: order.append(s)
    bud=int(args.get('budget') or 150000); cap=int(args.get('max_unit') or 30000); qty=int(args.get('qty',2))
    out=[]; spent=0; last=0
    for s in order[:int(args.get('max_items',12))]:
        if time.time()>cl or spent>=bud: break
        c=by[s]; q=1 if (c.get('shelf_hours') or 999)<48 else qty
        time.sleep(max(0,10.5-(time.time()-last))); last=time.time()
        r=httpx.post(b+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=20)
        if r.status_code!=402: out.append({'sku':s,'st':r.status_code}); continue
        o=r.json(); t=int(o.get('total') or 0)
        if t<=0 or t/q>cap or t/q>0.6*c['list_price'] or spent+t>bud: out.append({'sku':s,'skip':t}); continue
        p=o['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        rr=httpx.post(b+'/api/supply',headers=h,json={'quote':o['quote'],'tx_hash':tx},timeout=30)
        out.append({'sku':s,'qty':q,'total':t,'st':rr.status_code})
        if rr.status_code<300: spent+=t
    return {'open':True,'spent':spent,'log':out}