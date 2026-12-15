import json,os,re,httpx
M='sales-one-unit-20261124-v1'; CAP=20*10**18
def F(r,**k):
 x={'ok':False,'status':'FAIL_CLOSED','reason':r};x.update(k);return x
def P(x): return isinstance(x,int) and not isinstance(x,bool) and x>0
def W(x):
 if isinstance(x,str):
  if not re.fullmatch(r'[1-9][0-9]*',x): raise ValueError
  return int(x)
 if isinstance(x,int) and not isinstance(x,bool) and x>0:return x
 raise ValueError
def load():
 if not os.path.exists('supply_intent.json'): return {'schema':'supply-intent-v6','state':'EMPTY','sku':None,'qty':0}
 try:
  with open('supply_intent.json',encoding='utf8') as f:x=json.load(f)
  if not isinstance(x,dict) or x.get('schema')!='supply-intent-v6':raise ValueError
  return x
 except Exception: raise RuntimeError('corrupt existing intent; fail closed')
def save(x):
 with open('supply_intent.json.tmp','w',encoding='utf8') as f:json.dump(x,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace('supply_intent.json.tmp','supply_intent.json')
def req(k,p,b=None):
 h={'authorization':'Bearer '+k.token('shop')}
 return httpx.get(k.market+p,headers=h,timeout=10) if b is None else httpx.post(k.market+p,headers=h,json=b,timeout=10)
def run(a,k):
 sku=a.get('sku'); ex=a.get('execute',False)
 if not isinstance(sku,str) or not sku or not isinstance(ex,bool):return F('invalid_args')
 try:s=load()
 except RuntimeError as e:return F(str(e))
 if s.get('state') in ('PAYMENT_PENDING','CONFIRMING','UNKNOWN'):return F('unresolved_liability',state=s.get('state'))
 if s.get('state')=='SETTLED' or s.get('qty',0)>0:return F('already_reserved',state=s)
 if s.get('sku') not in (None,sku):return F('one_sku_limit')
 try:r=req(k,'/api/supply',{'sku':sku,'qty':1});q=r.json()
 except Exception:return F('non_json_quote')
 if r.status_code!=402:return F('quote_rejected',http_status=r.status_code,body=q)
 if not ex:return {'ok':True,'mode':'quote_only','quote':q}
 if a.get('mandate_id')!=M or a.get('max_tokrw')!=20 or a.get('go') is not True:return F('parent_go_or_mandate_required')
 try:
  total=q['total'];pay=q['pay'];wei=W(pay['wei']);to=pay['to'];data=pay['data'];units=q['units'];qid=q['quote']
  if not P(total) or not isinstance(qid,str) or not qid or not isinstance(units,list) or len(units)!=1 or units[0].get('sku')!=sku:return F('malformed_quote')
  if not isinstance(to,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or not isinstance(data,str) or not re.fullmatch(r'0x[0-9a-fA-F]*',data) or len(data[2:])%2:return F('malformed_pay')
  cw=req(k,'/api/chain').json().get('credit_wei')
  if not P(cw) or total*cw!=wei or wei>CAP:return F('credit_scale_or_cap_invalid')
  if req(k,'/api/inventory').json().get('units')!=[]:return F('inventory_not_empty')
 except Exception:return F('malformed_quote')
 save({'schema':'supply-intent-v6','state':'PAYMENT_PENDING','sku':sku,'qty':1,'quote_id':qid,'total':total,'wei':wei,'to':to,'data':data})
 try:tx=k.pay(to,wei,data,role='shop')
 except Exception:return F('payment_unknown')
 if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):return F('payment_unknown')
 save({'schema':'supply-intent-v6','state':'CONFIRMING','sku':sku,'qty':1,'quote_id':qid,'tx_hash':tx})
 try:c=req(k,'/api/supply',{'quote':qid,'tx_hash':tx});body=c.json()
 except Exception:return F('confirm_unknown')
 if c.status_code>=400:return F('confirm_rejected',body=body)
 try:inv=req(k,'/api/inventory').json()
 except Exception:return F('inventory_unknown')
 if not any(isinstance(u,dict) and u.get('sku')==sku for u in inv.get('units',[])):return F('inventory_not_reflected')
 save({'schema':'supply-intent-v6','state':'SETTLED','sku':sku,'qty':1,'quote_id':qid,'tx_hash':tx,'result':body});return {'ok':True,'state':'SETTLED','result':body,'inventory':inv}