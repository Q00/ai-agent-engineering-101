import httpx,time,json,hashlib,os
MAX_UNITS=20;MIN_H=86400;MIN_PROFIT=500;NET=210;FEE=1;MAX_AGE=600
GAS=500;STO=0.12;STODAYS=2;PS=50;MAXP=300
NF=set(['생활용품','가전','문구','잡화','의류','뷰티','주방','세제','화장지','기타'])

def _find(x):
    if isinstance(x,list):
        if x and all(isinstance(a,dict) for a in x) and any('sku' in a or 'unit' in a for a in x):return x
        for a in x:
            y=_find(a)
            if y is not None:return y
    elif isinstance(x,dict):
        for k in ('items','units','inventory','stock','data','body'):
            if k in x:
                y=_find(x[k])
                if y is not None:return y
    return None

def _pick(b):
    if isinstance(b,dict) and isinstance(b.get('units'),list) and b.get('quote'):return b
    for k in ('body','result','data'):
        v=b.get(k) if isinstance(b,dict) else None
        if isinstance(v,dict) and isinstance(v.get('units'),list) and v.get('quote'):return v
    return None

def _loc(b):
    if isinstance(b,dict):
        if isinstance(b.get('items'),list) or isinstance(b.get('units'),list):return b
        for k in ('body','result','data','inventory'):
            v=b.get(k)
            if isinstance(v,dict):
                y=_loc(v)
                if y is not None:return y
    return None

def _inv(kit,args):
    if getattr(kit,'testing',False) and args.get('_inventory_override') is not None:
        return [u for u in list(args['_inventory_override']) if isinstance(u,dict)]
    base=kit.market.rstrip('/');h={'authorization':'Bearer '+kit.token('shop')};seen={};tc=None
    for pg in range(MAXP):
        r=httpx.get(base+'/api/inventory',params={'page':pg,'page_size':PS},headers=h,timeout=20)
        if r.status_code!=200:raise Exception('inv %s'%r.status_code)
        try:body=r.json()
        except Exception:raise Exception('inv nojson')
        L=_loc(body)
        if L is None:raise Exception('inv shape')
        if tc is None:
            for k in ('total_count','item_count'):
                if isinstance(L.get(k),int):tc=L[k];break
        rows=_find(L) or []
        if not rows:break
        new=0
        for u in rows:
            if isinstance(u,dict) and u.get('unit') and u['unit'] not in seen:
                seen[u['unit']]=u;new+=1
        if new==0:raise Exception('no_progress pg=%d'%pg)
    else:raise Exception('not_exhausted')
    us=list(seen.values())
    if tc is not None and len(us)!=tc:raise Exception('count_mismatch %d!=%d'%(len(us),tc))
    return us

def _cnt(us,now):
    s=set();n=0
    for u in us:
        i=u.get('unit')
        if i and i in s:continue
        if i:s.add(i)
        e=u.get('expires_at')
        if e is None or float(e)>now:n+=1
    return n

def _food(u):
    c=u.get('category')
    return True if c is None else str(c) not in NF

def _gp(kit):
    return 'data/purchase_guards_test.json' if getattr(kit,'testing',False) else 'data/purchase_guards.json'

def _load(p):
    try:return json.load(open(p))
    except Exception:return {'settled':[]}

def _lock(key):
    d='data/locks';p=os.path.join(d,key+'.lock')
    try:
        os.makedirs(d,exist_ok=True);fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except Exception:return None
    try:os.write(fd,str(int(time.time())).encode());os.fsync(fd)
    finally:os.close(fd)
    return p

def run(args,kit):
    a=args or {};sku=str(a.get('sku') or '');g=a.get('grade');sale=int(a.get('sale_price') or 0)
    qty=1;ex=bool(a.get('execute',False)) and not a.get('dry_run')
    if not sku or g not in ('A','B','C') or sale<=0:return {'ok':False,'reason':'invalid_args'}
    now=time.time();ov=a.get('_quote_override');sim=getattr(kit,'testing',False) and ov is not None
    try:n=_cnt(_inv(kit,a),now)
    except Exception as e:return {'ok':False,'reason':'inventory_unavailable','error':str(e)[:120]}
    if n+qty>MAX_UNITS:return {'ok':False,'reason':'max_units','current':n,'max':MAX_UNITS}
    if sim:q=ov
    else:
        try:q=_pick(httpx.post(kit.market.rstrip('/')+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=15).json())
        except Exception as e:return {'ok':False,'reason':'quote_error','error':str(e)[:120]}
        if not q:return {'ok':False,'reason':'no_quote'}
    us=q.get('units') or [];total=int(q.get('total') or 0);u=us[0] if us else{}
    if len(us)!=qty or u.get('sku')!=sku or u.get('grade')!=g:return {'ok':False,'reason':'unit_mismatch'}
    sto=STO*STODAYS*qty
    gross=sale-sale*FEE//100-NET*qty
    profit=gross-total-GAS-sto
    cap=gross-GAS-sto-MIN_PROFIT
    if total<=0:return {'ok':False,'reason':'bad_quote_total','total':total}
    if total>cap:return {'ok':False,'reason':'cost_above_cap','total':total,'cap':round(cap,2),'profit':round(profit,2)}
    if profit<MIN_PROFIT:return {'ok':False,'reason':'profit_too_low_net','total':total,'profit':round(profit,2),'min':MIN_PROFIT}
    e=u.get('expires_at')
    if e is None:
        if _food(u):return {'ok':False,'reason':'food_no_expiry_not_buyable'}
    else:
        left=float(e)-now
        if left<MIN_H:return {'ok':False,'reason':'shelf_too_short','left_h':round(left/3600,2)}
    if not (0<=now-float(u.get('supplied_at') or 0)<=MAX_AGE):return {'ok':False,'reason':'quote_stale'}
    pay=q.get('pay') or {}
    if 'to' not in pay or 'data' not in pay or int(pay.get('wei') or 0)!=total*10**15:return {'ok':False,'reason':'bad_pay_terms'}
    key=hashlib.sha256((str(q.get('quote'))+'|'+str(u.get('unit',''))+'|'+str(total)).encode()).hexdigest()[:24]
    gp=_gp(kit);gd=_load(gp)
    if key in gd.get('settled',[]):return {'ok':False,'reason':'duplicate_quote_already_paid','key':key}
    plan={'ok':True,'sku':sku,'grade':g,'total':total,'cap':round(cap,2),'profit':round(profit,2),'unit':u.get('unit'),'key':key,'units_before':n,'left_h':None if e is None else round((float(e)-now)/3600,2)}
    if not ex:plan['dry_run']=True;return plan
    lk=_lock(key)
    if lk is None:return {'ok':False,'reason':'duplicate_or_lock_held','key':key}
    gd=_load(gp);gd.setdefault('settled',[]).append(key)
    try:
        tmp=gp+'.tmp';open(tmp,'w').write(json.dumps(gd));os.replace(tmp,gp)
    except Exception:pass
    tx=kit.pay(pay['to'],str(int(pay['wei'])),pay['data'],role='shop')
    h=tx[0] if isinstance(tx,(list,tuple)) else tx
    if sim:
        rec=dict(plan);rec.update({'tx_hash':h,'submit_status':200,'submit':'simulated','ts':int(now),'ok':True,'receipt_verified':True,'sim':True})
        return rec
    r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':q['quote'],'tx_hash':h},timeout=20)
    try:sb=r.json()
    except Exception:sb=r.text[:200]
    ok=r.status_code<400
    rec=dict(plan);rec.update({'tx_hash':h,'submit_status':r.status_code,'submit':sb,'ts':int(now),'ok':ok})
    try:open('data/purchase_log.json','a').write(json.dumps(rec,ensure_ascii=False)+'\n')
    except Exception:pass
    if not ok:return {'ok':False,'reason':'submit_failed_no_retry','tx_hash':h,'status':r.status_code,'body':sb}
    tgt=u.get('unit')
    try:
        ids=set(x.get('unit') for x in _inv(kit,a) if isinstance(x,dict))
        rec['receipt_verified']=bool(tgt) and tgt in ids;rec['units_after']=len(ids)
    except Exception:rec['receipt_verified']=False
    if not rec.get('receipt_verified'):rec['ok']=False;rec['reason']='unverified_receipt_no_retry'
    return rec
