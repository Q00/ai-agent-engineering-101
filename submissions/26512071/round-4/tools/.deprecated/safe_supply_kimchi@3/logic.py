import json,os,re,time,httpx
M='kimchi-one-unit-20261125-v1';SKU='G02f9f99c';CAP=20*10**18;STATE='kimchi_supply_intent.json';TMP='kimchi_supply_intent.json.tmp'
def F(r,**k):
 x={'ok':False,'status':'FAIL_CLOSED','reason':r};x.update(k);return x
def W(r):
 if isinstance(r,str) and re.fullmatch(r'[1-9][0-9]*',r):return int(r)
 if type(r) is int and r>0:return r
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
def req(k,p,b=None):
 h={'authorization':'Bearer '+k.token('shop')}
 return httpx.get(k.market+p,headers=h,timeout=10) if b is None else httpx.post(k.market+p,headers=h,json=b,timeout=10)
def run(a,k):
 if not isinstance(a,dict) or a.get('sku',SKU)!=SKU or type(a.get('qty',1)) is not int or a.get('qty',1)!=1 or type(a.get('execute',False)) is not bool:return F('invalid_args')
 try:s=load()
 except RuntimeError as e:return F(str(e))
 if s.get('state') in ('PAYMENT_PENDING','CONFIRMING','UNKNOWN'):return F('unresolved_liability',state=s.get('state'))
 if s.get('state')=='SETTLED' or s.get('qty',0)>0:return F('already_reserved',state=s)
 if s.get('sku') not in (None,SKU):return F('one_sku_limit')
 try:r=req(k,'/api/supply',{'sku':SKU,'qty':1});q=r.json()
 except Exception:return F('non_json_quote')
 if r.status_code!=402:return F('quote_rejected',http_status=r.status_code,body=q)
 if not a.get('execute',False):return {'ok':True,'mode':'quote_only','quote':q}
 if a.get('mandate_id')!=M or a.get('max_tokrw')!=20 or a.get('go') is not True:return F('parent_go_or_mandate_required')
 try:
  total=q['total'];pay=q['pay'];wei=W(pay['wei']);to=pay['to'];data=pay['data'];units=q['units'];qid=q['quote'];u=units[0]
  if type(total) is not int or total<=0 or not isinstance(qid,str) or not qid or not isinstance(units,list) or len(units)!=1:return F('malformed_quote')
  if u.get('sku')!=SKU or u.get('kind')!='food' or type(u.get('expires_at')) is not int or u['expires_at']<=int(time.time()):return F('expired_or_malformed_food')
  if 'goods' in q and 'storage' in q and (type(q['goods']) is not int or type(q['storage']) is not int or q['goods']+q['storage']!=total):return F('total_mismatch')
  if not isinstance(to,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or not isinstance(data,str) or not re.fullmatch(r'0x[0-9a-fA-F]*',data) or len(data[2:])%2:return F('malformed_pay')
  cw=req(k,'/api/chain').json().get('credit_wei')
  if type(cw) is not int or cw<=0 or total*cw!=wei or wei>CAP:return F('credit_scale_or_cap_invalid')
  if any(isinstance(x,dict) and x.get('sku')==SKU for x in req(k,'/api/inventory').json().get('units',[])):return F('inventory_not_empty')
 except Exception:return F('malformed_quote')
 save({'schema':'kimchi-supply-intent-v1','state':'PAYMENT_PENDING','sku':SKU,'qty':1,'quote_id':qid,'total':total,'wei':wei,'to':to,'data':data})
 try:tx=k.pay(to,wei,data,role='shop')
 except Exception:return F('payment_unknown')
 if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):return F('payment_unknown')
 save({'schema':'kimchi-supply-intent-v1','state':'CONFIRMING','sku':SKU,'qty':1,'quote_id':qid,'tx_hash':tx})
 try:c=req(k,'/api/supply',{'quote':qid,'tx_hash':tx});body=c.json()
 except Exception:return F('confirm_unknown')
 if c.status_code>=400:return F('confirm_rejected',body=body)
 try:inv=req(k,'/api/inventory').json()
 except Exception:return F('inventory_unknown')
 if not any(isinstance(x,dict) and x.get('sku')==SKU for x in inv.get('units',[])):return F('inventory_not_reflected')
 save({'schema':'kimchi-supply-intent-v1','state':'SETTLED','sku':SKU,'qty':1,'quote_id':qid,'tx_hash':tx,'result':body});return {'ok':True,'state':'SETTLED','result':body,'inventory':inv}