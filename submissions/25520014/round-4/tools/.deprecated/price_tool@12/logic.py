import json,time,statistics,math,httpx,datetime

def ts(v):
    if isinstance(v,(int,float)): return v
    try: return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
    except Exception: return 0

def run(args,kit):
    now=time.time(); entries=[]; start=1796218800
    if not args.get('dry_run'):
        with open('appliance_start.json','w') as f: json.dump({'start':start},f)
    with httpx.Client(timeout=30,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
        def get(p,params=None):
            r=c.get(kit.market+p,params=params); r.raise_for_status(); return r.json()
        cat={x['sku']:x for x in get('/api/catalog')}; inv=get('/api/inventory'); page=get('/api/ledger',{'after':-500})
        while page:
            entries.extend(page); first=page[0]['seq']
            if first<=1: break
            prev=get('/api/ledger',{'after':max(0,first-501)}); page=[e for e in prev if e['seq']<first]
            if not page: raise RuntimeError('원장 이전 페이지 누락')
    sales={}; full={}
    for e in entries:
        d=e.get('data',{}); sku=d.get('sku') or d.get('item'); p=d.get('price') or d.get('amount'); t=ts(e.get('ts'))
        if e.get('kind')=='settle' and sku and isinstance(p,(int,float)):
            full.setdefault(sku,[]).append(p)
            if now-172800<=t<=now: sales.setdefault(sku,[]).append((t,p,d.get('grade')))
    result={}; dbg={}; adbg={}
    for u in inv['units']:
        sku=u['sku']; x=cat.get(sku)
        if not x: continue
        rows=sales.get(sku,[]); same=[p for t,p,g in rows if g==u.get('grade') and now-t<=86400]
        if not same: same=[p for t,p,g in rows if g==u.get('grade')]
        fallback=[p for t,p,g in rows if now-t<=86400]
        if not fallback: fallback=[p for t,p,g in rows]
        base=statistics.median(same or fallback) if (same or fallback) else x['list_price']*.7
        grain=x['category']=='식품>시리얼/곡물/콩류>곡물'; cost=u['cost']; appliance='가전' in x.get('category','')
        if grain:
            target=(min(same)-100) if same else ((min(fallback)-100) if fallback else base*.96)
            p=max(math.floor(target/100)*100,math.ceil((cost*1.05+210)/.99))
        elif appliance:
            factor=1.03 if now<start else max(0,1-.1*int((now-start)//43200)); p=max(math.ceil(211/.99),math.ceil((cost*factor+210)/.99))
        else:
            p=max(math.floor(base*.9),math.ceil(211/.99)); expiry=ts(u.get('expires_at'))
            if x.get('kind')=='food' and expiry and expiry-now<86400: p=min(p,max(1,cost-1))
        if grain: dbg.setdefault(sku,[]).append({'cost':cost,'price':p,'base':base,'grade':u.get('grade')})
        if appliance: adbg.setdefault(sku,[]).append({'name':str(u.get('name'))[:30],'cost':cost,'price':p,'grade':u.get('grade')})
        row=result.setdefault(sku,{'price':p,'updated':int(now),'grain':grain,'by_grade':{}}); key=str(u.get('grade')); old=row['by_grade'].get(key)
        row['by_grade'][key]={'price':(min(p,old['price']) if appliance and old else max(p,old['price']) if old else p),'base':base}; row['price']=row['by_grade'][key]['price']; row['base']=base; row.setdefault('units',[]).append({'cost':cost,'price':p,'grade':u.get('grade')})
        if appliance and full.get(sku): row['market_median']=statistics.median(full[sku])
        elif rows: row['market_median']=statistics.median([q for t,q,g in rows])
    if not args.get('dry_run'):
        with open('prices.json','w',encoding='utf8') as f: json.dump(result,f,ensure_ascii=False)
    return {'priced':len(result),'ledger_entries':len(entries),'appliance_start':start,'grain_debug':dbg,'appliance_debug':adbg}
