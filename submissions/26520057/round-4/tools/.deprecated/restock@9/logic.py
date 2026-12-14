import json,time,httpx
STAPLE=['G42d033fd','G1f5bc355','G00b8acf0','Gab7c8b3d','G35745411','Gdd41552f','G36ca7485','G02f9f99c','G0467ce40','G0622f5a0','G0161459b','G3314c8d9','G5c96ee78','G0011e806']
def run(args,kit):
    b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
    w=httpx.get(b+'/api/restock',headers=h,timeout=10).json()
    if not w.get('open'): return {'open':False,'window':w}
    end=time.time()+w['closes_at']-w['now']-12
    cat=httpx.get(b+'/api/catalog',timeout=20).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    by={x['sku']:x for x in cat if isinstance(x,dict) and x.get('sku')}
    want=[]
    try:
        for l in open('logs/wanted.jsonl'):
            d=json.loads(l)
            if time.time()-d.get('ts',0)<6*3600: want+=d.get('skus',[])
    except (OSError,ValueError): pass
    order=[]
    for s in list(args.get('skus') or [])+want[::-1]+STAPLE:
        if s in by and s not in order: order.append(s)
    cap=int(args.get('max_unit',30000)); bud=int(args.get('budget',150000)); qty=int(args.get('qty',2))
    out=[]; spent=0; last=0
    for s in order[:int(args.get('max_items',12))]:
        if time.time()>end or spent>=bud: break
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
