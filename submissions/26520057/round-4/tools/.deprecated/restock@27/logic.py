import json,time,httpx
STAPLE=['G17d416cc','G5e1cf31d','G53c53244','G6d1c997b','Ge27b5835','Gab7c8b3d','G1f5bc355','G159be1f8','G42d033fd','G045659e8','G35745411','G5c96ee78','G36ca7485','Gdd41552f','G0d8316fb','G02595b69','G0622f5a0','G00b8acf0','G02f9f99c','G0467ce40']
def run(args,kit):
    b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; t0=time.time()
    w=httpx.get(b+'/api/restock',headers=h,timeout=10).json()
    if not w.get('open'):
        gap=w['opens_at']-w['now']
        if gap>60: return {'open':False,'opens_in':gap,'sleep':max(5,gap-30)}
        time.sleep(gap+1); w=httpx.get(b+'/api/restock',headers=h,timeout=10).json()
        if not w.get('open'): return {'open':False,'window':w}
    end=min(time.time()+w['closes_at']-w['now']-10,t0+168)
    cat=httpx.get(b+'/api/catalog',timeout=20).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    by={x['sku']:x for x in cat if isinstance(x,dict) and x.get('sku')}
    held={}
    try:
        for u in httpx.get(b+'/api/inventory',headers=h,timeout=10).json().get('units') or []:
            ex=u.get('expires_at')
            if not ex or float(ex)-time.time()>6*3600: held[u.get('sku')]=held.get(u.get('sku'),0)+1
    except Exception: pass
    want=[]; asks={}
    try:
        for l in open('logs/wanted.jsonl'):
            try: d=json.loads(l)
            except ValueError: continue   # one broken line must not hide every pre-order
            if time.time()-d.get('ts',0)<6*3600 and d.get('source')!='forum':
                for s0 in (d.get('preorder') or d.get('skus') or []): asks.setdefault(s0,[]).append((d.get('who'),d.get('source')))
    except (OSError,ValueError): pass
    want=[k for k,v in asks.items() if len({w for w,_ in v})>=2 or (len(v)>=2 and all(src!='unmet' for _,src in v))]   # silent 'unmet' guesses need two different households   # 다나 11-26: only 19% of one-off pre-orders were bought; buy what was asked twice (same or different customers)
    order=[]; nw=0; pre=set()
    for s in list(args.get('skus') or []):
        if s in by and s not in order: order.append(s)
    for s in want[::-1]:
        if nw>=3: break
        if s in by and s not in order: order.append(s); nw+=1; pre.add(s)
    try:   # market best sellers of the last 12 h (shop_desk keeps customers/_market.json), bought even when the shelf is full
        by_s={}
        for t,s2,v in json.load(open('customers/_market.json')).get('rows',[]): by_s.setdefault(s2,[]).append(v)
        hot={s2:sorted(v)[len(v)//2] for s2,v in by_s.items() if len(v)>=8}
    except Exception: hot={}
    try: n_units=len(httpx.get(b+'/api/inventory',headers=h,timeout=10).json().get('units') or [])
    except Exception: n_units=999
    if n_units>=80: hot={}   # ponytail: full shelf -> no best-seller buying; cash is the score
    for s2 in sorted(hot,key=lambda k:-len(by_s[k])):
        if s2 in by and s2 not in order and held.get(s2,0)==0: order.append(s2)
    total=0
    try: total=len(httpx.get(b+'/api/inventory',headers=h,timeout=10).json().get('units') or [])
    except Exception: pass
    if total<60:   # ponytail: fixed 60-unit cap; above it only pre-orders are bought (cash is the score, stock counts for nothing)
        for s in STAPLE:
            if s in by and s not in order: order.append(s)
    bud=min(int(args.get('budget',400000)),25000); out=[]; spent=0; last=0   # 다나 11-26: hard cap per call (the agent calls restock twice a window)
    for s in order:
        if time.time()+11>end or spent>=bud: break
        c=by[s]; sh=c.get('shelf_hours') or 999; q=1 if s in pre or s in hot else 4 if sh>=168 else 3 if sh>=48 else 1   # a pre-order is one customer's one unit
        if held.get(s,0)>=(1 if (s in pre or s in hot) else 2 if sh>=168 else 1): out.append({'sku':s,'skip':'held','n':held[s]}); continue
        time.sleep(max(0,10.5-(time.time()-last))); last=time.time()
        r=httpx.post(b+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=15)
        if r.status_code!=402: out.append({'sku':s,'st':r.status_code}); continue
        o=r.json(); t=int(o.get('total') or 0); gd=int(o.get('goods') or t)
        if t<=0 or gd/q>30000 or gd/q>0.6*c['list_price'] or spent+t>bud or (s in hot and (t/q*1.03+210)/0.99>hot[s]*0.95): out.append({'sku':s,'skip':gd}); continue   # a best seller must still leave margin at 5% under market
        need=(24 if s in pre else min(72,0.5*sh))*3600; bad=[]   # a waiting customer takes it within the day
        for u in o.get('units') or []:
            if not isinstance(u,dict): continue
            ex=u.get('expires_at')
            short=c.get('kind')=='food' and bool(ex) and float(ex)-time.time()<need
            if short or (u.get('grade')=='C' and sh<168 and s not in pre): bad.append(u.get('grade'))   # a customer asked for this one: C is fine if the shelf life holds
        if bad: out.append({'sku':s,'skip':'old stock','grades':bad}); continue
        p=o['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        rr=httpx.post(b+'/api/supply',headers=h,json={'quote':o['quote'],'tx_hash':tx},timeout=20)
        out.append({'sku':s,'qty':q,'total':t,'st':rr.status_code})
        if rr.status_code<300: spent+=t
    return {'open':True,'spent':spent,'log':out}
