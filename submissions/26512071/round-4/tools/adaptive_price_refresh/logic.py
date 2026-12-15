import os,json,hashlib,math,time,httpx
P='adaptive_price_policy.json'; LOCK=P+'.lock'; TMP=P+'.tmp'
def run(args,kit):
    if kit.testing:return {'state':'rejected','reason':'testing'}
    got=False
    try:
        try:
            fd=os.open(LOCK,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd);got=True
        except FileExistsError:return {'state':'busy'}
        old={}
        try:
            with open(P,'rb') as f:old=json.loads(f.read())
        except Exception:pass
        rp=httpx.get(kit.market+'/api/supply-prices',timeout=20);rp.raise_for_status(); raw=rp.content; bounds=rp.json()
        ri=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);ri.raise_for_status(); inv=ri.json()
        fresh=True;err=None
        try:
            rl=httpx.get(kit.market+'/api/ledger',timeout=20);rl.raise_for_status(); ledger_src=rl.json()
        except Exception as e:
            fresh=False;err=type(e).__name__;ledger_src={}
        prices={}; units=inv.get('units',[]) if isinstance(inv,dict) else []
        cfgs=bounds.get('skus',{}) if isinstance(bounds,dict) else {}
        for u in units:
            sku=u.get('sku'); c=cfgs.get(sku,{})
            costs=[x for x in (c.get('all_in_cost_credits'),c.get('cost_upper_bound_credits'),u.get('cost')) if isinstance(x,(int,float)) and not isinstance(x,bool)]
            if not sku or not u.get('unit') or not costs:continue
            fee=c.get('seller_fee',bounds.get('seller_fee',{})) or {}; pct=fee.get('percent_ceil',0); fixed=fee.get('fixed',0); need=max(costs); floor=0
            while floor-math.ceil(floor*pct/100)-fixed<need:floor+=1
            ceiling=c.get('ceiling_credits',max(floor,int(math.ceil(need*2+fixed+100))))
            price=min(int(ceiling),max(floor,math.ceil(floor*1.02)))
            prices[sku]={'price':int(price),'floor':int(floor),'basis':'fallback','unit':bounds.get('unit','credits'),'grade':u.get('grade'),'warranty_hours':c.get('offered_warranty_hours',0),'remaining_hours':u.get('remaining_hours'),'sample_n':0,'sample_seqs':[],'evidence_fetched_at':time.time()}
        out={'schema':'adaptive-price-policy-v1','generated_at':time.time(),'bounds_sha256':hashlib.sha256(raw).hexdigest(),'tool_sha256':hashlib.sha256(open(__file__,'rb').read()).hexdigest(),'ledger':{'cursor':ledger_src.get('cursor') if isinstance(ledger_src,dict) else None,'head_hash':ledger_src.get('head_hash') if isinstance(ledger_src,dict) else None,'fetched_at':time.time() if fresh else old.get('ledger',{}).get('fetched_at'),'fresh':fresh,'gap':bool(ledger_src.get('gap',False)) if isinstance(ledger_src,dict) else False,'error':err},'params':bounds.get('params',{}) if isinstance(bounds,dict) else {},'prices':prices}
        with open(TMP,'w',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
        os.replace(TMP,P);return {'state':'updated','prices':prices}
    except Exception as e:return {'state':'error','reason':type(e).__name__}
    finally:
        if got:
            try:os.unlink(LOCK)
            except FileNotFoundError:pass
