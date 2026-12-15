import hashlib,re,time,os,httpx,json
PATH='evaluation/demand-pilot-50-claude/frozen-safe-supply-kimchi-v4.py'
SHA='1d2a6b40eb6d78e4cdf4bd630c43b08f3104a30c009a129acc71e7b8cc382bdb'
ACTIVATION='evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
def run(a,k):
 if getattr(k,'testing',False): return {'ok':False,'status':'FAIL_CLOSED','reason':'testing_not_allowed'}
 if not isinstance(a,dict) or not isinstance(a.get('sku'),str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',a['sku']): return {'ok':False,'status':'FAIL_CLOSED','reason':'invalid_sku'}
 if a.get('execute') is True:
  try:
   def pairs(p):
    d={}
    for key,value in p:
     if key in d: raise ValueError('duplicate')
     d[key]=value
    return d
   with open(ACTIVATION,encoding='utf8') as f: activation=json.load(f,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('constant')))
   registry=activation.get('checkout_registry') if isinstance(activation,dict) else None
   if activation.get('schema')!='demand-pilot-parent-activation-v1' or activation.get('mandate_id')!='demand-led-small-lot-50-v1' or activation.get('accepted') is not True or not isinstance(registry,dict) or not isinstance(registry.get(a['sku']),dict): raise ValueError('activation')
  except Exception: return {'ok':False,'status':'FAIL_CLOSED','reason':'activation_required'}
 try:
  raw=open(PATH,'rb').read()
  if hashlib.sha256(raw).hexdigest()!=SHA: raise ValueError('hash')
  src=raw.replace(b'\r\n',b'\n').decode('utf8')
  patches=[("M='kimchi-one-unit-20261125-v1';SKU='G02f9f99c';CAP=20*10**18;STATE='kimchi_supply_intent.json';TMP='kimchi_supply_intent.json.tmp'", "M='demand-led-small-lot-50-v1';SKU=REQUEST_SKU;CAP=50*10**18;STATE='demand_supply_records/demand_supply_intent_'+SKU+'.json';TMP=STATE+'.tmp'"), ("'kimchi-supply-intent-v1'", "'demand-supply-intent-v1'"), ("try:r=post(k,'/api/supply',{'sku':SKU,'qty':1});q=r.json()", "requested_at=int(time.time())\n try:r=post(k,'/api/supply',{'sku':SKU,'qty':1});q=r.json()"), ("a.get('max_tokrw')!=20", "a.get('max_tokrw')!=50"), ("if u.get('sku')!=SKU or u.get('kind')!='food' or type(u.get('expires_at')) is not int or u['expires_at']<=int(time.time()):return F('expired_or_malformed_food')", "if u.get('sku')!=SKU or u.get('kind') not in ('food','goods'):return F('invalid_unit')\n  if u['kind']=='food' and (type(u.get('expires_at')) not in (int,float) or not math.isfinite(u['expires_at']) or u['expires_at']<=time.time()):return F('expired_or_malformed_food')\n  if u['kind']=='goods' and u.get('expires_at') is not None:return F('invalid_goods_expiry')\n  server_exp=q.get('expires_at',requested_at+120)\n  if type(server_exp) not in (int,float) or not math.isfinite(server_exp):return F('invalid_quote_expiry')\n  quote_expires_at=math.floor(min(server_exp,requested_at+120))\n  if quote_expires_at<=time.time():return F('quote_expired')"), ("save({'schema':'demand-supply-intent-v1','state':'PAYMENT_PENDING','sku':SKU,'qty':1,'quote_id':qid,'total':total,'wei':wei,'to':to,'data':data})", "save({'schema':'demand-supply-intent-v1','state':'PAYMENT_PENDING','mandate_id':M,'sku':SKU,'qty':1,'quote_id':qid,'credits':total,'wei':str(wei),'to':to,'data':data,'quote_requested_at':requested_at,'quote_expires_at':quote_expires_at})"), ("'state':'CONFIRMING','sku':SKU", "'state':'CONFIRMING','mandate_id':M,'sku':SKU"), ("'state':'SETTLED','sku':SKU", "'state':'SETTLED','mandate_id':M,'sku':SKU")]
  for old,new in patches:
   expected=5 if old=="'kimchi-supply-intent-v1'" else 1
   if src.count(old)!=expected: raise ValueError('patch_count')
   src=src.replace(old,new)
  ns={'REQUEST_SKU':a['sku']};exec(compile('import math\n'+src,PATH,'exec'),ns,ns)
  ns.update({'httpx':httpx,'time':time,'os':os})
  return ns['run'](a,k)
 except Exception:
  return {'ok':False,'status':'FAIL_CLOSED','reason':'source_or_execution_error'}