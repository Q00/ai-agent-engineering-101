import os, json, time, math, hashlib, statistics
import httpx

CACHE='adaptive_price_policy.json'
LOCK=CACHE+'.lock'
TMP=CACHE+'.tmp'

def _sha(x):
    return hashlib.sha256(x).hexdigest()

def _json(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def _read_cache():
    try:
        with open(CACHE,'rb') as f: return json.loads(f.read().decode())
    except Exception: return None

def _save(obj):
    fd=None
    try:
        fd=os.open(LOCK,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:
        return {'state':'busy'}
    try:
        with open(TMP,'w',encoding='utf-8') as f:
            json.dump(obj,f,ensure_ascii=False,separators=(',',':'))
            f.flush(); os.fsync(f.fileno())
        os.replace(TMP,CACHE)
        return None
    finally:
        try: os.close(fd)
        except Exception: pass
        try: os.unlink(LOCK)
        except FileNotFoundError: pass

def _get_inventory(kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
    r.raise_for_status(); return r.json()

def run(args,kit):
    if getattr(kit,'testing',False): return {'state':'rejected','reason':'testing'}
    if not isinstance(args,dict): return {'state':'rejected','reason':'invalid_args'}
    bounds=args.get('bounds')
    if not isinstance(bounds,dict): return {'state':'rejected','reason':'invalid_bounds'}
    now=int(args.get('now',time.time()))
    try: inv=_get_inventory(kit)
    except Exception as e: inv=None
    units=(inv or {}).get('units',[]) if isinstance(inv,dict) else []
    bysku={}
    for u in units:
        if isinstance(u,dict) and u.get('sku'):
            bysku.setdefault(u['sku'],[]).append(u)
    seller=bounds.get('seller_fee',{})
    pct=seller.get('percent_ceil',0); fixed=seller.get('fixed',0)
    if not isinstance(pct,(int,float)) or not isinstance(fixed,(int,float)): return {'state':'rejected','reason':'invalid_fee'}
    params=bounds.get('params',{}) if isinstance(bounds.get('params',{}),dict) else {}
    min_n=int(params.get('minimum_sample_n',3)); min_s=int(params.get('minimum_seller_count',1))
    window=int(params.get('window_seconds',604800)); maxage=int(params.get('max_policy_age_seconds',86400))
    margin=float(params.get('fallback_margin',0.05))
    rows=args.get('data',[]); rows=rows if isinstance(rows,list) else []
    prices={}
    for sku,b in bounds.items():
        if sku in ('seller_fee','params') or not isinstance(b,dict): continue
        us=bysku.get(sku,[])
        exact=next((u for u in us if u.get('sku')==sku),None)
        if not exact or exact.get('grade') is None: continue
        cost=max(b.get('all_in_cost_credits',0),b.get('cost_upper_bound_credits',0))
        if not isinstance(cost,(int,float)): continue
        floor=max(1,math.ceil((cost+fixed)/(1-pct/100))) if pct<100 else None
        if floor is None: continue
        valid=[]; sellers=set(); seqs=[]
        for r in rows:
            if not isinstance(r,dict): continue
            ts=r.get('ts'); amount=r.get('amount');
            if not isinstance(ts,int) or ts>now or now-ts>window or type(amount) is not int or amount<=0: continue
            if r.get('sku')!=sku or r.get('grade') is None: continue
            if r.get('kind')=='food':
                ex=r.get('expires_at'); ux=exact.get('expires_at')
                if not isinstance(ex,int) or not isinstance(ux,int) or abs((ex-ts)-(ux-now))>int(b.get('life_tolerance_seconds',86400)): continue
            valid.append(amount); sellers.add(r.get('seller')); 
            if isinstance(r.get('seq'),int): seqs.append(r['seq'])
        if len(valid)>=min_n and len(sellers)>=min_s:
            valid.sort(); q=valid[(len(valid)-1)//4]; med=statistics.median(valid)
            price=max(floor,math.floor((q+med)/2)); basis='market'
        else:
            price=math.ceil(floor*(1+margin)); basis='fallback'
        prices[sku]={'price':int(price),'floor':int(floor),'basis':basis,'unit':exact.get('unit_id',exact.get('unit')),'grade':exact.get('grade'),'warranty_hours':b.get('offered_warranty_hours',0),'remaining_hours':(exact.get('expires_at')-now if isinstance(exact.get('expires_at'),int) else None),'sample_n':len(valid),'sample_seqs':sorted(set(seqs)),'evidence_fetched_at':now}
    ledger=args.get('ledger',{}) if isinstance(args.get('ledger',{}),dict) else {}
    obj={'schema':'adaptive-price-policy-v1','generated_at':now,'bounds_sha256':_sha(_json(bounds).encode()),'tool_sha256':_sha(open(__file__,'rb').read()) if '__file__' in globals() else '','ledger':{'cursor':ledger.get('cursor'),'head_hash':ledger.get('head_hash'),'fetched_at':now,'fresh':bool(args.get('force',False) or rows),'gap':ledger.get('gap',False),'error':ledger.get('error')},'params':params,'prices':prices}
    old=_read_cache()
    if not prices and old and now-int(old.get('generated_at',0))<=maxage:
        obj=old; obj['ledger']['fresh']=False
    saved=_save(obj)
    if saved: return saved
    return {'state':'ok','prices':prices,'cache':CACHE,'fresh':obj.get('ledger',{}).get('fresh',False)}
