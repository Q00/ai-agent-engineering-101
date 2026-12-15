import json, os, tempfile, httpx
MANDATE='sales-one-unit-20261124-v1'
CAP_WEI=20*10**18

def fail(reason, **kw):
    x={'ok':False,'status':'FAIL_CLOSED','reason':reason}; x.update(kw); return x

def load():
    if not os.path.exists('supply_intent.json'):
        return {'schema':'supply-intent-v4','state':'EMPTY','sku':None,'qty':0}
    try:
        with open('supply_intent.json',encoding='utf-8') as f: x=json.load(f)
        if not isinstance(x,dict) or x.get('schema')!='supply-intent-v4': raise ValueError()
        return x
    except Exception: raise RuntimeError('corrupt existing intent; fail closed')

def save(x):
    fd,p=tempfile.mkstemp(prefix='supply_intent.',suffix='.tmp'); os.close(fd)
    with open(p,'w',encoding='utf-8') as f:
        json.dump(x,f,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
    os.replace(p,'supply_intent.json')

def req(kit,path,body=None):
    h={'authorization':'Bearer '+kit.token('shop')}
    if body is None: return httpx.get(kit.market+path,headers=h,timeout=10)
    return httpx.post(kit.market+path,json=body,headers=h,timeout=10)

def positive_int(x): return isinstance(x,int) and not isinstance(x,bool) and x>0

def run(args,kit):
    sku=args.get('sku'); execute=args.get('execute',False)
    if not isinstance(sku,str) or not sku or not isinstance(execute,bool): return fail('invalid_args')
    try: st=load()
    except RuntimeError as e: return fail(str(e))
    if st.get('state') in ('PAYMENT_PENDING','CONFIRMING','UNKNOWN'): return fail('unresolved_liability',state=st.get('state'))
    if st.get('state')=='SETTLED' or st.get('qty',0)>0: return fail('already_reserved',state=st)
    if st.get('sku') not in (None,sku): return fail('one_sku_limit')
    r=req(kit,'/api/supply',{'sku':sku,'qty':1})
    try: q=r.json()
    except Exception: return fail('non_json_quote',http_status=r.status_code)
    if r.status_code!=402: return fail('quote_rejected',http_status=r.status_code,body=q)
    if not execute: return {'ok':True,'mode':'quote_only','quote':q}
    if args.get('mandate_id')!=MANDATE or args.get('max_tokrw')!=20 or args.get('go') is not True: return fail('parent_go_or_mandate_required')
    try:
        total=q['total']; pay=q['pay']; wei=pay['wei']; to=pay['to']; data=pay['data']; units=q['units']; quote_id=q['quote']
        if not positive_int(total) or not positive_int(wei) or not isinstance(quote_id,str) or not quote_id: return fail('malformed_quote')
        if not isinstance(to,str) or not to.startswith('0x') or len(to)!=42: return fail('malformed_pay_to')
        if not isinstance(data,str) or not data.startswith('0x') or len(data)%2: return fail('malformed_pay_data')
        if not isinstance(units,list) or len(units)!=1 or not isinstance(units[0],dict) or units[0].get('sku')!=sku: return fail('invalid_units')
    except Exception: return fail('malformed_quote')
    try:
        cr=req(kit,'/api/chain.credit_wei')
        cb=cr.json(); cw=cb.get('credit_wei')
        if not positive_int(cw) or total*cw!=wei or wei>CAP_WEI: return fail('credit_scale_or_cap_invalid')
    except Exception: return fail('credit_scale_unavailable')
    intent={'schema':'supply-intent-v4','state':'PAYMENT_PENDING','sku':sku,'qty':1,'quote_id':quote_id,'total':total,'wei':wei,'to':to,'data':data}
    save(intent)
    try: tx=kit.pay(to,wei,data,role='shop')
    except Exception: intent['state']='UNKNOWN'; save(intent); return fail('payment_unknown')
    if not isinstance(tx,str) or not tx.startswith('0x') or len(tx)<10: intent['state']='UNKNOWN'; save(intent); return fail('payment_unknown')
    intent.update({'state':'CONFIRMING','tx_hash':tx}); save(intent)
    try: c=req(kit,'/api/supply',{'quote':quote_id,'tx_hash':tx}); body=c.json()
    except Exception: intent['state']='UNKNOWN'; save(intent); return fail('confirm_unknown')
    if c.status_code>=400: intent['state']='UNKNOWN'; save(intent); return fail('confirm_rejected',body=body)
    try: inv=req(kit,'/api/inventory'); ib=inv.json(); got=ib.get('units',[])
    except Exception: intent['state']='UNKNOWN'; save(intent); return fail('inventory_unknown')
    if not any(isinstance(u,dict) and u.get('sku')==sku for u in got): intent['state']='UNKNOWN'; save(intent); return fail('inventory_not_reflected')
    intent.update({'state':'SETTLED','result':body}); save(intent)
    return {'ok':True,'state':'SETTLED','result':body,'inventory':ib}
