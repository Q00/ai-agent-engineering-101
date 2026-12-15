import os,json,time,math,httpx
CACHE='adaptive_price_cache.json'
def readj(p):
    with open(p,'r',encoding='utf-8') as f:return json.load(f)
def run(args,kit):
    try:b=readj(args.get('bounds_file','adaptive_price_bounds.json'))
    except Exception:return {'state':'rejected','reason':'bounds_unavailable'}
    if not isinstance(b,dict) or not isinstance(b.get('skus'),dict) or not isinstance(b.get('ledger'),dict):return {'state':'rejected','reason':'invalid_bounds'}
    now=int(args.get('now',time.time()));window=int(args.get('recent_seconds',86400));page=int(args.get('page_limit',100));mp=int(args.get('max_pages_per_refresh',10))
    try:
        old=readj(CACHE)
        if not(isinstance(old,dict) and isinstance(old.get('cursor'),int) and isinstance(old.get('settles'),list)):raise ValueError()
    except Exception:old={'cursor':0,'last_hash':'','settles':[],'evidence_fetched_at':0}
    cur=old['cursor'];last=old.get('last_hash','');rows=[];fresh=False;gap=False
    try:
        for _ in range(mp):
            x=httpx.get(b['ledger']['url'],params={'after':cur,'limit':page},timeout=30).json()
            if not isinstance(x,list):raise ValueError()
            if not x:fresh=True;break
            for r in x:
                if not isinstance(r,dict) or type(r.get('seq')) is not int or r['seq']!=cur+1 or (cur and r.get('prev')!=last):gap=True;break
                cur=r['seq'];last=str(r.get('hash',''));rows.append(r)
            if gap or len(x)<page: fresh=not gap;break
    except Exception:fresh=False
    state=old
    if fresh:
        keep=[]
        for r in old.get('settles',[])+rows:
            d=r.get('data',{});ts=r.get('ts')
            if r.get('kind') not in ('settle','settled','SALE','sale') or type(d.get('amount')) is not int or d['amount']<=0:continue
            if isinstance(ts,(int,float)) and ts<=now and ts>=now-window:keep.append(r)
        state={'cursor':cur,'last_hash':last,'settles':keep[-5000:],'evidence_fetched_at':now}
        t=CACHE+'.tmp'
        with open(t,'w',encoding='utf-8') as f:json.dump(state,f,separators=(',',':'));f.flush();os.fsync(f.fileno())
        os.replace(t,CACHE)
    prices=[]
    for sku,bd in b['skus'].items():
        vals=[];shops=set()
        for r in state.get('settles',[]):
            d=r.get('data',{})
            if d.get('sku')==sku and d.get('grade')==bd.get('grade') and d.get('warranty_hours')==bd.get('offered_warranty_hours') and d.get('shop')!=kit.shop_url:vals.append(d['amount']);shops.add(d.get('shop'))
        if len(vals)<int(args.get('min_samples',1)) or len(shops)<int(args.get('min_sellers',1)):continue
        p=math.ceil(sorted(vals)[(len(vals)-1)//2]*(10000+int(args.get('margin_bps',0)))/10000)+int(args.get('fixed_fee',0));ceilv=bd.get('ceiling_credits',args.get('ceiling_credits'))
        if ceilv is not None:p=min(p,int(ceilv))
        cost=int(bd.get('all_in_cost_credits',bd.get('cost_upper_bound_credits',args.get('cost_upper_bound',0))));pct=float(args.get('percent_ceil',0));fee=int(args.get('fixed_fee',0))
        while p-math.ceil(p*pct/100)-fee<cost:p+=1
        prices.append({'sku':sku,'unit':bd.get('unit'),'price':p})
    return {'state':'ok','fresh':fresh,'prices':prices,'cursor':state.get('cursor',0),'evidence_fetched_at':state.get('evidence_fetched_at',0),'busy':False}