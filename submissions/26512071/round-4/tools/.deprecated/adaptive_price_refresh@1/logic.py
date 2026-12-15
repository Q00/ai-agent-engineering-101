import os,json,time,hashlib,math,statistics,httpx

def run(args,kit):
    if kit.testing: return {"state":"rejected","reason":"testing"}
    bf=args.get('bounds_file','adaptive_price_bounds.json')
    try:
        raw=open(bf,'rb').read(); bounds=json.loads(raw.decode())
        if not isinstance(bounds,dict) or len(raw)!=len(raw): raise ValueError()
        bsha=hashlib.sha256(raw).hexdigest()
        for k in ('skus','ceiling_credits'):
            if k not in bounds: raise ValueError()
        if not isinstance(bounds['skus'],list): raise ValueError()
        now=int(args.get('now',time.time())); recent=int(args.get('recent_seconds',604800))
        page=int(args.get('page_limit',100)); pages=int(args.get('max_pages_per_refresh',3))
        mins=int(args.get('min_samples',3)); minsellers=int(args.get('min_sellers',2))
        ceil=int(args.get('ceiling_credits',bounds['ceiling_credits'])); pc=int(args.get('percent_ceil',5)); fixed=int(args.get('fixed_fee',0)); margin=int(args.get('margin_bps',100))
        cache={}; cp='adaptive_price_cache.json'
        try: cache=json.load(open(cp))
        except Exception: cache={}
        cursor=cache.get('cursor',0); head=cache.get('last_hash'); rows=[]; fresh=True; gap=False; err=None
        url=bounds.get('ledger_url','/api/ledger')
        for _ in range(pages):
            r=httpx.get(kit.market+url,params={'after':cursor,'limit':page},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); d=r.json()
            batch=d.get('events',d if isinstance(d,list) else []); new=False
            for e in batch:
                if not isinstance(e,dict) or not isinstance(e.get('seq'),int): continue
                if e['seq']>cursor: rows.append(e); cursor=max(cursor,e['seq']); new=True
            nh=d.get('head_hash') if isinstance(d,dict) else None
            if d.get('gap') if isinstance(d,dict) else False: gap=True
            if not new: break
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); inv.raise_for_status(); il=inv.json(); il=il.get('items',il if isinstance(il,list) else [])
        prices={}
        for spec in bounds['skus']:
            if not isinstance(spec,dict): continue
            sku=spec.get('sku'); item=next((x for x in il if isinstance(x,dict) and x.get('sku')==sku),None)
            if not item: continue
            grade=item.get('grade'); warranty=item.get('warranty_hours'); vals=[]; seqs=[]; sellers=set()
            for e in rows:
                if e.get('kind')!='settle' or e.get('round')!=bounds.get('round') or e.get('sku')!=sku or e.get('grade')!=grade or e.get('warranty_hours')!=warranty: continue
                ts=e.get('ts'); amount=e.get('amount')
                if not isinstance(amount,int) or isinstance(amount,bool) or amount<=0 or not isinstance(ts,(int,float)) or ts>now or now-ts>recent: continue
                if e.get('shop_url')==kit.shop_url or e.get('shop')==kit.shop_url or e.get('buyer') in set(spec.get('exclude_buyers',[])) or e.get('shop') in set(spec.get('exclude_shops',[])): continue
                vals.append(amount); seqs.append(e['seq']); sellers.add(e.get('shop'))
            cost=max(int(spec.get('cost_upper_bound',0)),int(item.get('cost',0)))
            if len(vals)>=mins and len(sellers)>=minsellers:
                vals.sort(); q=vals[(len(vals)-1)//4:(len(vals)*3)//4+1]; price=int(statistics.median(q)); basis='market'
            else:
                price=max(cost, int(math.ceil(cost*(10000+margin)/10000))); basis='fallback'
            price=min(ceil,price); prices[sku]={'price':price,'floor':cost,'basis':basis,'unit':item.get('unit'),'grade':grade,'warranty_hours':warranty,'remaining_hours':item.get('remaining_hours'),'sample_n':len(vals),'sample_seqs':seqs,'evidence_fetched_at':now}
        out={'schema':'adaptive-price-policy-v1','generated_at':now,'bounds_sha256':bsha,'tool_sha256':hashlib.sha256(open(__file__,'rb').read()).hexdigest(),'ledger':{'cursor':cursor,'head_hash':head,'fetched_at':now,'fresh':fresh,'gap':gap,'error':err},'params':{'recent_seconds':recent,'min_samples':mins,'min_sellers':minsellers,'percent_ceil':pc,'fixed_fee':fixed,'margin_bps':margin},'prices':prices}
        lock='adaptive_price_policy.json.lock'
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.close(fd)
        try:
            with open('adaptive_price_policy.json.tmp','w') as f: json.dump(out,f,ensure_ascii=False,separators=(',',':')); f.flush(); os.fsync(f.fileno())
            os.replace('adaptive_price_policy.json.tmp','adaptive_price_policy.json')
        finally: os.unlink(lock)
        return {'state':'ok','prices':prices,'fresh':fresh,'gap':gap}
    except Exception as e:
        return {'state':'error','reason':type(e).__name__}
