import json, os, time, httpx

def fail(reason, **kw):
    x={'ok':False,'status':'FAIL_CLOSED','reason':reason}; x.update(kw); return x

def load():
    p='supply_intent.json'
    if not os.path.exists(p): return {'schema':'supply-intent-v1','state':'EMPTY','spent_credits':0,'sku':None,'qty':0,'mandate_id':None}
    try:
        with open(p,encoding='utf-8') as f: x=json.load(f)
        if not isinstance(x,dict) or x.get('schema')!='supply-intent-v1': raise ValueError()
        return x
    except Exception: raise RuntimeError('corrupt existing intent; fail closed')

def save(x):
    tmp='supply_intent.json.tmp'
    with open(tmp,'w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False,sort_keys=True)
    os.replace(tmp,'supply_intent.json')

def run(args, kit):
    sku=args.get('sku'); execute=bool(args.get('execute',False)); mandate=args.get('mandate_id'); cap=float(args.get('max_tokrw',20))
    if not isinstance(sku,str) or not sku or cap<=0: return fail('invalid_args')
    try: st=load()
    except RuntimeError as e: return fail(str(e))
    if st.get('state') in ('PAYMENT_PENDING','UNKNOWN'): return fail('unresolved_liability',state=st['state'])
    if st.get('state')=='SETTLED': return fail('already_settled',state=st)
    if st.get('qty',0)>0 or st.get('sku') not in (None,sku): return fail('one_unit_or_sku_limit',state=st)
    if not execute:
        r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':1},headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
        try: body=r.json()
        except Exception: return fail('non_json_quote',http_status=r.status_code)
        return {'ok':r.status_code==402,'mode':'quote_only','http_status':r.status_code,'quote':body}
    if not isinstance(mandate,str) or not mandate: return fail('missing_mandate_id')
    r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':1},headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
    try: q=r.json()
    except Exception: return fail('non_json_quote',http_status=r.status_code)
    pay=q.get('pay',{}) if isinstance(q,dict) else {}; total=q.get('total'); wei=pay.get('wei'); to=pay.get('to'); data=pay.get('data'); quote=q.get('quote')
    if r.status_code!=402 or not quote or not isinstance(total,(int,float)) or not all(isinstance(v,str) and v for v in (to,wei,data)): return fail('invalid_quote',quote=q)
    chain=httpx.get(kit.market+'/api/chain',timeout=5)
    try: credit_wei=int(chain.json()['credit_wei'])
    except Exception: return fail('missing_credit_wei')
    if int(wei)!=int(total)*credit_wei: return fail('pay_value_mismatch',total=total,wei=wei,credit_wei=credit_wei)
    if int(total)>int(cap*1000) or st.get('spent_credits',0)+int(total)>int(cap*1000): return fail('cap_exceeded',total=total)
    st.update({'schema':'supply-intent-v1','state':'PAYMENT_PENDING','mandate_id':mandate,'sku':sku,'qty':1,'quote':quote,'expected':{'to':to,'wei':wei,'data':data,'total':total},'spent_credits':st.get('spent_credits',0)+int(total),'created_at':time.time()}); save(st)
    try: tx=kit.pay(to,int(wei),data,role='shop')
    except Exception as e: st['state']='UNKNOWN'; st['error']=str(e); save(st); return fail('payment_unknown',state=st)
    if not isinstance(tx,str) or not tx: st['state']='UNKNOWN'; save(st); return fail('missing_tx_hash',state=st)
    st['tx_hash']=tx; save(st)
    try: rr=httpx.post(kit.market+'/api/supply',json={'quote':quote,'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); body=rr.json()
    except Exception as e: st['state']='UNKNOWN'; st['error']=str(e); save(st); return fail('confirm_unknown',state=st)
    if rr.status_code>=500 or rr.status_code>=400: st['state']='UNKNOWN'; save(st); return fail('confirm_unknown',state=st,response=body)
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json(); st['state']='SETTLED'; st['inventory']=inv; save(st); return {'ok':True,'state':'SETTLED','response':body,'inventory':inv}
