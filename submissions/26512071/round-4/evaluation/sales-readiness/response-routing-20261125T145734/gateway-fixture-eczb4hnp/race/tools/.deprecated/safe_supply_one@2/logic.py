import json, os, tempfile, httpx

MANDATE='sales-one-unit-20261124-v1'
CAP=20

def fail(reason, **kw):
    out={'ok':False,'status':'FAIL_CLOSED','reason':reason}; out.update(kw); return out

def load():
    p='supply_intent.json'
    if not os.path.exists(p):
        return {'schema':'supply-intent-v1','state':'EMPTY','spent_credits':0,'sku':None,'qty':0}
    try:
        with open(p,encoding='utf-8') as f: x=json.load(f)
        if not isinstance(x,dict) or x.get('schema')!='supply-intent-v1': raise ValueError()
        if x.get('state') in ('PAYMENT_PENDING','UNKNOWN'): return x
        return x
    except Exception: raise RuntimeError('corrupt existing intent; fail closed')

def quote(kit, sku):
    r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':1},headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
    try: body=r.json()
    except Exception: return fail('non_json_quote',http_status=r.status_code)
    return {'ok':r.status_code==402,'mode':'quote_only','http_status':r.status_code,'quote':body}

def run(args, kit):
    sku=args.get('sku'); execute=bool(args.get('execute',False))
    if not isinstance(sku,str) or not sku: return fail('invalid_args')
    try: st=load()
    except RuntimeError as e: return fail(str(e))
    if st.get('state') in ('PAYMENT_PENDING','UNKNOWN'): return fail('unresolved_liability',state=st['state'])
    if st.get('state')=='SETTLED' or st.get('qty',0)>0: return fail('already_reserved',state=st)
    if st.get('sku') not in (None,sku): return fail('one_sku_limit',state=st)
    if not execute: return quote(kit,sku)
    if args.get('mandate_id') != MANDATE: return fail('invalid_mandate')
    try: cap=int(args.get('max_tokrw',CAP))
    except Exception: return fail('invalid_cap')
    if cap != CAP: return fail('cap_must_equal_20')
    return fail('gas_upper_bound_unverifiable_no_gas_override',required='estimateGas*gasPrice*12//10 included in cap; no payment attempted')
