import json,time,urllib.request,urllib.error
NET=210
def _req(u,t,b=None):
    h={'accept':'application/json'}
    if t: h['authorization']='Bearer '+t
    d=None
    if b is not None:
        d=json.dumps(b).encode();h['content-type']='application/json'
    r=urllib.request.Request(u,data=d,headers=h,method='POST' if d else 'GET')
    try:
        with urllib.request.urlopen(r,timeout=30) as x: return x.status,json.loads(x.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try: return e.code,json.loads(e.read().decode() or '{}')
        except Exception: return e.code,{}
    except Exception as e: return 0,{'error':str(e)}
def _p(units,total,sp,mp,mh,now,st,gas,uh):
    q=0;bad=[];rev=0;fee=0;rows=[]
    for u in units:
        n=max(1,int(u.get('qty',1)));q+=n
        g=str(u.get('grade') or '')
        s=int(sp.get(g,sp.get('default',0)) or 0)
        e=u.get('expires_at');rem=None
        if e is not None:
            rem=(float(e)-float(now))/3600.0
            if rem<mh: bad.append([u.get('sku'),round(rem,2)])
        hc=0.15 if (rem is not None and rem<uh) else 0.0
        eff=int(s*(1-hc));sf=eff//100
        rev+=n*eff;fee+=n*(sf+NET+st)
        rows.append({'grade':g,'qty':n,'list':s,'eff':eff,'net':eff-sf-NET-st,'rem_h':None if rem is None else round(rem,2)})
    fee+=gas;prof=rev-fee-int(total)
    noc=[r['grade'] for r in rows if r['eff']<=0]
    return {'qty':q,'revenue':rev,'fees':fee,'goods':int(total),'gas':gas,'profit':prof,'needed':mp*max(q,1),'short_shelf':bad,'noprice':noc,'units':rows,'pass':bool(q>0 and not bad and not noc and prof>=mp*max(q,1))}
def _inv(q,cur,mx,lu):
    c=cur
    if c is None and lu is not None: c=sum(max(0,int(u.get('qty',1))) for u in lu)
    a=None if c is None else int(c)+int(q)
    return {'current':c,'after':a,'max':mx,'over':bool(a is not None and mx is not None and a>int(mx))}
def run(args,kit):
    sku=str(args.get('sku',''));qty=max(1,min(20,int(args.get('qty',1))))
    grade=str(args.get('grade') or '')
    sp=args.get('sale_prices') or {}
    if not sp and args.get('sale_price'):
        sp={grade or 'default':int(args['sale_price']),'default':int(args['sale_price'])}
    sp={str(k):int(v) for k,v in sp.items()}
    mp=int(args.get('min_profit',500));mh=float(args.get('min_shelf_hours',24))
    st=int(args.get('storage_cost_per_unit',60));gas=int(args.get('gas_cost',200))
    uh=float(args.get('urgency_hours',48))
    mx=args.get('max_units',20);mx=None if mx is None else int(mx)
    cur=args.get('current_units');cur=None if cur is None else int(cur)
    ex=bool(args.get('execute',False));now=time.time()
    out={'ok':False,'sku':sku,'qty':qty,'dry_run':not ex}
    snap=args.get('quote_snapshot')
    if snap is not None:
        units=snap.get('units') or [{'sku':sku,'grade':grade,'qty':qty,'expires_at':snap.get('expires_at')}]
        tot=int(snap.get('total',0))
        p=_p(units,tot,sp,mp,mh,float(snap.get('now',now)),st,gas,uh)
        i=_inv(qty,cur,mx,None)
        out.update({'plan':p,'inventory':i});out['ok']=bool(p['pass'] and not i['over'] and tot>0)
        return out
    if getattr(kit,'testing',False):
        out['error']='network disabled in test';return out
    b=str(kit.market).rstrip('/');tok=kit.token('shop')
    s1,rs=_req(b+'/api/restock',None)
    if not rs.get('open'):
        out.update({'error':'supply_closed','restock':rs});return out
    s2,q=_req(b+'/api/supply',tok,{'sku':sku,'qty':qty})
    if s2!=402 or not q.get('pay'):
        out.update({'error':'no_quote','status':s2,'quote':q});return out
    units=q.get('units') or [];tot=int(q.get('total',0))
    p=_p(units,tot,sp,mp,mh,now,st,gas,uh)
    live=None
    s3,iv=_req(b+'/api/inventory',tok)
    if s3==200 and isinstance(iv,dict) and isinstance(iv.get('units'),list): live=iv['units']
    i=_inv(qty,cur,mx,live)
    out.update({'plan':p,'inventory':i,'quote_id':q.get('quote')})
    if not (p['pass'] and not i['over'] and tot>0):
        out['error']='rejected';return out
    out['ok']=True
    if not ex: return out
    pay=q['pay']
    tx=kit.pay(pay.get('to'),int(pay.get('wei')),pay.get('data'),'shop')
    out['tx_hash']=tx
    s4,cf=_req(b+'/api/supply',tok,{'quote':q.get('quote'),'tx_hash':tx})
    out.update({'confirm_status':s4,'confirm':cf,'ok':s4==200})
    try:
        with open('data/purchases.jsonl','a',encoding='utf-8') as f:
            f.write(json.dumps({'ts':int(now),'sku':sku,'qty':qty,'total':tot,'tx':tx},ensure_ascii=False)+'\n')
    except Exception as e: out['log_error']=str(e)
    return out
