import json,os,re,time,httpx
M='kimchi-one-unit-20261125-v1';SKU='G02f9f99c';CAP=20*10**18;STATE='kimchi_supply_intent.json';TMP='kimchi_supply_intent.json.tmp'
def F(r,**k):
 x={'ok':False,'status':'FAIL_CLOSED','reason':r};x.update(k);return x
def W(x):
 if type(x) is int and x>0:return x
 if isinstance(x,str) and re.fullmatch(r'[1-9][0-9]*',x):return int(x)
 raise ValueError
def load():
 if not os.path.exists(STATE):return {'schema':'kimchi-supply-intent-v1','state':'EMPTY','sku':None,'qty':0}
 try:
  with open(STATE,encoding='utf8') as f:x=json.load(f)
  if not isinstance(x,dict) or x.get('schema')!='kimchi-supply-intent-v1':raise ValueError
  return x
 except Exception:raise RuntimeError('corrupt existing intent; fail closed')
def save(x):
 with open(TMP,'w',encoding='utf8') as f:json.dump(x,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(TMP,STATE)
def get(k,p):return httpx.get(k.market+p,headers={'authorization':'Bearer '+k.token('shop')},timeout=10)
def post(k,p,b):return httpx.post(k.market+p,headers={'authorization':'Bearer '+k.token('shop')},json=b,timeout=10)
def obj(r):
 if r.status_code!=200:return None
 try:
  x=r.json();return x if isinstance(x,dict) else None
 except Exception:return None
def valid_units(x):return isinstance(x,dict) and isinstance(x.get('units'),list) and all(isinstance(u,dict) for u in x['units'])
def run(a,k):
 if not isinstance(a,dict) or a.get('sku',SKU)!=SKU or type(a.get('qty',1)) is not int or a.get('qty',1)!=1 or type(a.get('execute',False)) is not bool:return F('invalid_args')
 try:s=load()
 except RuntimeError as e:return F(str(e))
 if s.get('state') in ('PAYMENT_PENDING','CONFIRMING','UNKNOWN'):return F('unresolved_liability',state=s.get('state'))
 if s.get('state')=='SETTLED' or s.get('qty',0)>0:return F('already_reserved',state=s)
 try:r=post(k,'/api/supply',{'sku':SKU,'qty':1});q=r.json()
 except Exception:return F('non_json_quote')
 if r.status_code!=402 or not isinstance(q,dict):return F('quote_rejected',http_status=r.status_code,body=q)
 if not a.get('execute',False):return {'ok':True,'mode':'quote_only','quote':q}
 if a.get('mandate_id')!=M or a.get('max_tokrw')!=20 or a.get('go') is not True:return F('parent_go_or_mandate_required')
 try:
  total=q['total'];goods=q['goods'];storage=q['storage'];pay=q['pay'];wei=W(pay['wei']);to=pay['to'];data=pay['data'];qid=q['quote'];us=q['units']
  if type(total) is not int or total<=0 or type(goods) is not int or goods<=0 or type(storage) is not int or storage<0 or goods+storage!=total:return F('total_mismatch')
  if not isinstance(qid,str) or not qid or not isinstance(us,list) or len(us)!=1 or not isinstance(us[0],dict):return F('malformed_quote')
  u=us[0]
  if u.get('sku')!=SKU or u.get('kind')!='food' or type(u.get('expires_at')) is not int or u['expires_at']<=int(time.time()):return F('expired_or_malformed_food')
  if not isinstance(to,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or not isinstance(data,str) or not re.fullmatch(r'0x[0-9a-fA-F]*',data) or len(data[2:])%2:return F('malformed_pay')
  ch=obj(get(k,'/api/chain'))
  if ch is None or type(ch.get('credit_wei')) is not int or ch['credit_wei']<=0:return F('chain_unavailable_or_malformed')
  if total*ch['credit_wei']!=wei or wei>CAP:return F('credit_scale_or_cap_invalid')
  inv=obj(get(k,'/api/inventory'))
  if inv is None or not valid_units(inv):return F('inventory_unavailable_or_malformed')
  if any(x.get('sku')==SKU for x in inv['units']):return F('inventory_not_empty')
 except Exception:return F('malformed_quote')
 save({'schema':'kimchi-supply-intent-v1','state':'PAYMENT_PENDING','sku':SKU,'qty':1,'quote_id':qid,'total':total,'wei':wei,'to':to,'data':data})
 try:tx=k.pay(to,wei,data,role='shop')
 except Exception:return F('payment_unknown')
 if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):return F('payment_unknown')
 save({'schema':'kimchi-supply-intent-v1','state':'CONFIRMING','sku':SKU,'qty':1,'quote_id':qid,'tx_hash':tx})
 try:c=post(k,'/api/supply',{'quote':qid,'tx_hash':tx});body=c.json()
 except Exception:return F('confirm_unknown')
 if c.status_code>=400:return F('confirm_rejected',body=body)
 inv=obj(get(k,'/api/inventory'))
 if inv is None or not valid_units(inv):return F('inventory_unavailable_or_malformed')
 if not any(x.get('sku')==SKU for x in inv['units']):return F('inventory_not_reflected')
 save({'schema':'kimchi-supply-intent-v1','state':'SETTLED','sku':SKU,'qty':1,'quote_id':qid,'tx_hash':tx,'result':body});return {'ok':True,'state':'SETTLED','result':body,'inventory':inv}