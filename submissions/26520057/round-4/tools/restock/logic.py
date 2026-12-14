import json,time,httpx,fcntl
STAPLE=['G17d416cc','G5e1cf31d','G53c53244','G6d1c997b','Ge27b5835','Gab7c8b3d','G1f5bc355','G159be1f8','G42d033fd','G045659e8','G35745411','G5c96ee78','G36ca7485','Gdd41552f','G0d8316fb','G02595b69','G0622f5a0','G00b8acf0','G02f9f99c','G0467ce40']
def run(args,kit):   # 다나 12-03: one restock at a time - the agent and cheapest-tick both bought rice in the same window (10 of 8)
    lk=open('logs/restock_window.json','a')
    try: fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError: lk.close(); return {'open':None,'busy':True,'sleep':60}
    try: return _run(args,kit)
    finally: fcntl.flock(lk,fcntl.LOCK_UN); lk.close()
def _run(args,kit):
    if time.time()>=1797238800: return {'open':False,'closing_sale':True,'sleep':330}   # 다나 12-14: no buying from 18:00, stock left at the 23:59 close counts zero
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
            if time.time()-d.get('ts',0)<24*3600 and d.get('source')!='forum':
                for s0 in (d.get('preorder') or d.get('skus') or []): asks.setdefault(s0,[]).append((d.get('who'),d.get('source')))
    except (OSError,ValueError): pass
    want=[k for k,v in asks.items() if len({w for w,src in v if src!='unmet'})>=2]   # 다나 11-27: only SKUs that two households asked for themselves
    want=sorted(want,key=lambda k:-len({w for w,_ in asks[k]}))[::-1]   # most households first (the loop below walks want[::-1])   # silent 'unmet' guesses need two different households   # 다나 11-26: only 19% of one-off pre-orders were bought; buy what was asked twice (same or different customers)
    order=[]; nw=0; pre=set()
    for s in list(args.get('skus') or []):
        if s in by and s not in order: order.append(s)
    for s in want[::-1]:
        if nw>=3: break
        if s in by and s not in order and held.get(s,0)==0: order.append(s); nw+=1; pre.add(s)
    pre0=set(pre)
    hot={}; ours_n={}
    try:   # 다나 11-26 turnover: refill only what sold at OUR shop (2+ in 24 h), one unit, when we hold none
        mj=json.load(open('customers/_market.json')); ours=set(mj.get('ours',[]))
        for r in mj.get('rows',[]):
            if len(r)>3 and r[3] in ours and r[0]>time.time()-24*3600: ours_n[r[1]]=ours_n.get(r[1],0)+1
    except Exception: pass
    for s2,n2 in sorted(ours_n.items(),key=lambda kv:-kv[1]):
        sh2=(by.get(s2) or {}).get('shelf_hours') or 999
        if n2>=2 and s2 in by and s2 not in order and held.get(s2,0)<(2 if n2>=3 else 1) and (sh2>=48 or n2>=3): order.append(s2); hot[s2]=(2 if n2>=3 else 1)
    try:   # 다나 11-26 (like olstjr): long-life staples that the whole market buys (rice 5kg, tea...): keep 1-2 on the shelf; food pays no storage and these do not expire soon
        allc={}
        for r in json.load(open('customers/_market.json')).get('rows',[]):
            if r[0]>time.time()-12*3600: allc[r[1]]=allc.get(r[1],0)+1
        for s2,n2 in sorted(allc.items(),key=lambda kv:-kv[1])[:40]:
            c2=by.get(s2) or {}
            if n2>=10 and c2.get('kind')=='food' and (c2.get('shelf_hours') or 0)>=300 and held.get(s2,0)<1 and s2 not in order: order.append(s2); hot[s2]=0
    except Exception: pass
    try:   # 다나 11-26: items customers report buying on the forum (3+ in 24 h) -> keep one
        fbc={}
        for row in json.load(open('customers/_market.json')).get('fb',[]):
            ts2,s2=row[0],row[1]
            if ts2>time.time()-24*3600: fbc[s2]=fbc.get(s2,0)+1
        for s2,n2 in sorted(fbc.items(),key=lambda kv:-kv[1]):
            tgt=3 if n2>=50 else 1
            if n2>=3 and s2 in by and s2 not in order and held.get(s2,0)<tgt:
                order.append(s2); hot[s2]=tgt
                if n2>=10: pre.add(s2)
    except Exception: pass
    total=0
    try: total=len(httpx.get(b+'/api/inventory',headers=h,timeout=10).json().get('units') or [])
    except Exception: pass
    if total<60:   # ponytail: fixed 60-unit cap; above it only pre-orders are bought (cash is the score, stock counts for nothing)
        for s in STAPLE:
            if s in by and s not in order: order.append(s)
    order=[s for s in order if s in pre0]
    # 다나 11-29: preorders lost money (bought, never collected, expired). Only Kleenex (durable, sells 10-16k) - 1 unit when none held
    # 다나 11-30: keep our proven sellers in stock (sold 4+ in 72h at a profit): Kleenex x2, sweet-potato sticks, 옛날과자, 알새우칩 x1
    # 다나 11-30: rice 5kg is the market's #1 seller (~290/day, median 15,300, wholesale ~10,200, 30-day shelf) - our main line, B+ only
    # 다나 11-30 (2): rice only. Kleenex: 13 sold +3,242 but 2 warranty refunds -25,221. Snacks: ~+100 a unit, not worth the budget
    # 다나 11-30 (3): also what our own customers keep asking for (24h, distinct households) with a margin and a shelf life of 4+ days
    #   취나물 44 households, 크리넥스 10, 그릭요거트 4, 둥굴레차 4, 쟈뎅 드립백 2 (+3,500 a unit)
    # 다나 11-30 (4): rice sells ~4 bags an hour since the per-grade forum line - first in line, keep 8
    # 다나 12-04: eggs (7 sold in 24h) and water (6) ran out between windows - keep more
    TGT={'G08f8a849':8,'G159be1f8':4,'G0746760c':6,'G5e1cf31d':1,'Ge7c7a1f6':3,'G0458707b':1,'G010b96aa':4,'G072229cb':3,'Gab7c8b3d':1,'Ga3ccc1d0':2,'G51cdde1a':1,'G00b8acf0':3,'G6e208aec':2,'G31c40343':2,'G180066f2':2,'G8165655f':2,'G65142db1':2,'Gb65279d2':1}   # 다나 12-01: more sales - 시금치/부추 (our visitors ask most), 계란 1번 (market #3)   # 다나 12-01: 닭가슴살 10팩 - one household asked 26 times, no shop stocks it, 30-day shelf   # 다나 11-30: 고구마스틱 back - asked again and again, sells at ~+500 with new-stock pricing
    BPLUS=set(TGT)-{'Ge7c7a1f6'}   # 다나 12-03: customers walk away from C grade (된장·둥굴레차·원두·칼국수 today) - all food B or better; Kleenex as before
    order=[k for k in TGT if k in by and held.get(k,0)<TGT[k]]; pre=set(order); hot=dict(hot,**{k:TGT[k] for k in order})   # 다나 11-27: no refills, forum or staple buys while we clear the shelf
    # 다나 11-30: fixed per-window cap; the agent's budget argument (50000) no longer limits it
    bud=100000; out=[]; spent=0; last=0
    # 다나 11-29: the cap is per window, not per call (the agent called restock 3x in one window = 31,072)
    wk=str(int(end)//600)
    try: wd=json.load(open('logs/restock_window.json'))
    except Exception: wd={}
    bud=max(0,bud-int(wd.get(wk,0)))   # 다나 11-26: hard cap per call (the agent calls restock twice a window)
    # 다나 11-30: rice in small lots, several quotes a window (a 3-bag quote came with 145,909 storage; 1-2 bag lots came without)
    order=[x for x in order for _ in range(6 if x=='G08f8a849' else 3 if (by[x].get('list_price') or 0)>=15000 else 1)]   # 다나 11-30: storage came only on lots over ~21,500 - rice one bag a lot
    # 다나 12-02: the storage backlog rides on the first SKU quoted in a window (seen: the first item is always the one with storage).
    # one free quote for a cheap SKU we do not buy goes first
    DEC='Gb6e54bed'
    if order and DEC in by and DEC not in order and time.time()+25<end:   # every call: confirmed 12-02 (decoy took 187,414; a later call in the same window put it on 취나물)
        try:
            r0=httpx.post(b+'/api/supply',headers=h,json={'sku':DEC,'qty':1},timeout=15); last=time.time()
            out.append({'decoy':DEC,'st':r0.status_code,'storage':int((r0.json() or {}).get('storage') or 0) if r0.status_code==402 else None})
            wd['decoy_'+wk]=1
        except Exception: pass
    for s in order:
        if time.time()+11>end or spent>=bud: break
        c=by[s]; sh=c.get('shelf_hours') or 999; q=(1 if (s=='G08f8a849' or (c.get('list_price') or 0)>=15000) else min(8,max(1,(hot.get(s) or 1)-held.get(s,0)))) if s in hot else 1 if s in pre else 4 if sh>=168 else 3 if sh>=48 else 1   # a pre-order is one customer's one unit
        if held.get(s,0)>=((hot.get(s) or 1) if (s in pre or s in hot) else 2 if sh>=168 else 1): out.append({'sku':s,'skip':'held','n':held[s]}); continue
        time.sleep(max(0,10.5-(time.time()-last))); last=time.time()
        r=httpx.post(b+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=15)
        if r.status_code!=402: out.append({'sku':s,'st':r.status_code}); continue
        o=r.json(); t=int(o.get('total') or 0); gd=int(o.get('goods') or t)
        st0=int(o.get('storage') or 0)
        if st0>max(2000,0.1*gd): out.append({'sku':s,'skip':'storage','storage':st0,'goods':gd,'q':q}); continue   # never pay a storage backlog bigger than 10% of the lot
        if t<=0 or gd/q>30000 or gd/q>0.66*c['list_price'] or spent+t>bud: out.append({'sku':s,'skip':gd,'total':t,'q':q,'why':'margin' if gd/q>0.66*c['list_price'] else 'budget' if spent+t>bud else 'other','quote':{k:v for k,v in o.items() if k not in ('units','pay')},'grades':[u.get('grade') for u in o.get('units') or [] if isinstance(u,dict)]}); continue   # a best seller must still leave margin at 5% under market
        need=(min(24,0.25*sh) if s in pre else min(72,0.5*sh))*3600; bad=[]
        if s=='Gab7c8b3d': need=max(need,96*3600)   # 12-11: 4 eggs expired in 3 days (bought with ~1 day left) - only lots with 4+ days   # a waiting customer takes it within the day
        for u in o.get('units') or []:
            if not isinstance(u,dict): continue
            ex=u.get('expires_at')
            short=c.get('kind')=='food' and bool(ex) and float(ex)-time.time()<need
            if short or (u.get('grade')=='C' and s!='Ge7c7a1f6' and (s not in pre or c.get('kind')=='goods' or s in BPLUS)): bad.append(u.get('grade'))   # 다나 11-30: C-grade goods break inside the warranty (2 Kleenex refunds) - goods only B+   # a customer asked for this one: C is fine if the shelf life holds
        if bad: out.append({'sku':s,'skip':'old stock','grades':bad}); continue
        p=o['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        rr=httpx.post(b+'/api/supply',headers=h,json={'quote':o['quote'],'tx_hash':tx},timeout=20)
        out.append({'sku':s,'qty':q,'total':t,'st':rr.status_code})
        if rr.status_code<300: spent+=t; held[s]=held.get(s,0)+q
    try: json.dump({wk:int(wd.get(wk,0))+int(spent),'decoy_'+wk:wd.get('decoy_'+wk,0)},open('logs/restock_window.json','w'))
    except Exception: pass
    return {'open':True,'spent':spent,'log':out}
