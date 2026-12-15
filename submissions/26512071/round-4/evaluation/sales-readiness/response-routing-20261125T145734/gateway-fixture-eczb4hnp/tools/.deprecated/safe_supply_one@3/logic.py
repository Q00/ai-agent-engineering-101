import json, os, tempfile, httpx
MANDATE='sales-one-unit-20261124-v1'; CAP=20
def fail(r,**k):
 x={'ok':False,'status':'FAIL_CLOSED','reason':r}; x.update(k); return x
def load():
 p='supply_intent.json'
 if not os.path.exists(p): return {'schema':'supply-intent-v2','state':'EMPTY','sku':None,'qty':0}
 try:
  with open(p,encoding='utf-8') as f:x=json.load(f)
  if not isinstance(x,dict) or x.get('schema')!='supply-intent-v2':raise ValueError()
  return x
 except Exception: raise RuntimeError('corrupt existing intent; fail closed')
def save(x):
 fd,p=tempfile.mkstemp(prefix='supply_intent.',suffix='.tmp');os.close(fd)
 with open(p,'w',encoding='utf-8') as f:json.dump(x,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(p,'supply_intent.json')
def post(kit,b):return httpx.post(kit.market+'/api/supply',json=b,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
def run(args,kit):
 sku=args.get('sku');execute=bool(args.get('execute',False))
 if not isinstance(sku,str) or not sku:return fail('invalid_args')
 try:st=load()
 except RuntimeError as e:return fail(str(e))
 if st.get('state') in ('PAYMENT_PENDING','UNKNOWN'):return fail('unresolved_liability',state=st.get('state'))
 if st.get('state')=='SETTLED' or st.get('qty',0)>0:return fail('already_reserved',state=st)
 if st.get('sku') not in (None,sku):return fail('one_sku_limit')
 r=post(kit,{'sku':sku,'qty':1})
 try:q=r.json()
 except Exception:return {'ok':False,'mode':'quote_only','reason':'non_json_quote','http_status':r.status_code}
 if r.status_code!=402:return {'ok':False,'mode':'quote_only','reason':'quote_rejected','http_status':r.status_code,'body':q}
 if not execute:return {'ok':True,'mode':'quote_only','quote':q}
 if args.get('mandate_id')!=MANDATE or args.get('max_tokrw')!=CAP:return fail('mandate_or_cap_invalid')
 if not args.get('go',False):return fail('parent_go_required')
 try:
  total=int(q['total']);pay=q['pay'];wei=int(pay['wei']);to=pay['to'];data=pay['data']
  if total<=0 or wei<=0 or total>CAP*1000000:return fail('overbudget',total=total)
 except Exception:return fail('malformed_quote')
 intent={'schema':'supply-intent-v2','state':'PAYMENT_PENDING','sku':sku,'qty':1,'quote':q,'to':to,'wei':wei};save(intent)
 try:tx=kit.pay(to,wei,data,role='shop')
 except Exception:intent['state']='UNKNOWN';save(intent);return fail('payment_unknown')
 if not isinstance(tx,str) or len(tx)<10:intent['state']='UNKNOWN';save(intent);return fail('payment_unknown')
 intent.update({'tx_hash':tx,'state':'CONFIRMING'});save(intent);c=post(kit,{'quote':q,'tx_hash':tx})
 try:body=c.json()
 except Exception:intent['state']='UNKNOWN';save(intent);return fail('confirm_unknown')
 if c.status_code>=500:intent['state']='UNKNOWN';save(intent);return fail('confirm_unknown',body=body)
 if c.status_code>=400:intent['state']='UNKNOWN';save(intent);return fail('confirm_rejected',body=body)
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:ib=inv.json()
 except Exception:intent['state']='UNKNOWN';save(intent);return fail('inventory_unknown')
 units=ib.get('units',[]) if isinstance(ib,dict) else []
 if not any(isinstance(u,dict) and u.get('sku')==sku for u in units):intent['state']='UNKNOWN';save(intent);return fail('inventory_not_reflected')
 intent['state']='SETTLED';intent['result']=body;save(intent);return {'ok':True,'state':'SETTLED','result':body,'inventory':ib}
