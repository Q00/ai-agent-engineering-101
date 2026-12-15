import json, os, time, hashlib, httpx

def run(args, kit):
    if args.get('execute') is not False or args.get('go') is not False:
        return {'ok':False,'reason':'execution_disabled_pending_audit'}
    if args.get('mandate_id')!='kimchi-one-unit-20261125-v1' or args.get('max_tokrw')!=20:
        return {'ok':False,'reason':'mandate_or_cap_mismatch'}
    r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':'G02f9f99c','qty':1},timeout=20)
    if r.status_code not in (200,402): return {'ok':False,'reason':'quote_http','status':r.status_code}
    q=r.json().get('quote',r.json())
    if not isinstance(q,dict): return {'ok':False,'reason':'missing_quote'}
    if q.get('sku')!='G02f9f99c' or q.get('qty')!=1: return {'ok':False,'reason':'quote_binding_mismatch'}
    total=q.get('total')
    if not isinstance(total,int) or total<=0: return {'ok':False,'reason':'invalid_total'}
    if total>20000: return {'ok':False,'reason':'cap_exceeded','total':total}
    pay=q.get('pay')
    if not isinstance(pay,dict) or not pay.get('to') or not pay.get('data') or not isinstance(pay.get('wei'),(str,int)): return {'ok':False,'reason':'invalid_pay'}
    state={'state':'quoted','mandate_id':'kimchi-one-unit-20251125-v1','sku':'G02f9f99c','qty':1,'quote_id':q.get('quote_id'),'quote_sha256':hashlib.sha256(kit.canon(q)).hexdigest(),'total_credits':total,'observed_at':int(time.time()),'payment_pending':False}
    with open(os.path.join(os.getcwd(),'kimchi_supply_intent.json'),'w',encoding='utf-8') as f: json.dump(state,f,sort_keys=True,separators=(',',':'))
    return {'ok':True,'execute':False,'purchase_authorized':False,'quote_id':q.get('quote_id'),'total_credits':total,'state':state}
