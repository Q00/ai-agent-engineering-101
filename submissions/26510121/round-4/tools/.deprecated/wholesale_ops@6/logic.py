import httpx,json,os,time,hashlib
BASE=lambda k:k.market.rstrip('/')
STATE='.runtime/wholesale_ops/pending.json'
def load():
 try:
  with open(STATE) as f:return json.load(f)
 except:return {}
def save(x):
 os.makedirs(os.path.dirname(STATE),exist_ok=True)
 with open(STATE,'w') as f:json.dump(x,f,ensure_ascii=False)
def run(a,k):
 op=a.get('op'); paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}
 try:
  h={'accept':'application/json'}
  if op in ('inventory','quote','pay'):h['authorization']='Bearer '+k.token('shop')
  if op in paths:
   r=httpx.get(BASE(k)+paths[op],headers=h,timeout=30)
   try:b=r.json()
   except:b=r.text
   return {'ok':r.is_success,'status':r.status_code,'body':b}
  if op=='quote':
   r=httpx.post(BASE(k)+'/api/supply',headers=h,json={'sku':a.get('sku'),'qty':a.get('qty')},timeout=30)
   try:b=r.json()
   except:b=r.text
   return {'ok':r.status_code==402,'status':r.status_code,'body':b,'observed_at':int(time.time())}
  if op!='pay':return {'ok':False,'error':'invalid_op'}
  q=a.get('quote') or {}; p=q.get('pay') or {}; now=int(time.time())
  if not all(x in p for x in ('to','wei','data')):return {'ok':False,'error':'invalid_pay'}
  chain=httpx.get(BASE(k)+'/api/chain',timeout=30).json()
  expected=chain.get('market_address'); cw=int(chain.get('credit_wei',0)); maxwei=50000*cw
  if expected and p['to'].lower()!=expected.lower():return {'ok':False,'error':'wrong_recipient','expected_to':expected}
  if int(p['wei'])<=0 or int(p['wei'])>maxwei:return {'ok':False,'error':'max_wei','max_wei':maxwei}
  exp=q.get('expires_at') or q.get('expires')
  if exp is not None and now>int(exp):return {'ok':False,'error':'expired','observed_at':now}
  quote_id=q.get('quote')
  if not quote_id:return {'ok':False,'error':'missing_quote_id'}
  digest=q.get('digest')
  if digest:
   canonical=json.dumps({'quote':quote_id,'total':q.get('total'),'goods':q.get('goods'),'storage':q.get('storage'),'units':q.get('units')},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
   if digest not in (hashlib.sha256(canonical).hexdigest(),hashlib.sha256(str(quote_id).encode()).hexdigest()):return {'ok':False,'error':'digest_mismatch'}
  key=str(quote_id); st=load()
  if st.get('quote_id')==key:return {'ok':False,'error':'already_submitted','confirmation':st.get('confirmation')}
  observed=int(a.get('observed_at') or q.get('observed_at') or now)
  if now-observed>120:return {'ok':False,'error':'quote_observation_stale'}
  if getattr(k,'testing',False):tx='0x'+'0'*64
  else:tx=k.pay(p['to'],int(p['wei']),p['data'],role='shop')
  confirmation={'type':'supply_transfer_confirmation','quote':quote_id,'tx_hash':tx,'expected_to':expected,'observed_at':observed,'max_wei':maxwei,'wei':int(p['wei'])}
  save({'quote_id':key,'tx_hash':tx,'confirmation':confirmation})
  r=httpx.post(BASE(k)+'/api/supply',headers=h,json={'quote':quote_id,'tx_hash':tx},timeout=90)
  try:b=r.json()
  except:b=r.text
  return {'ok':r.is_success,'status':r.status_code,'body':b,'tx_hash':tx,'confirmation':confirmation}
 except Exception as e:return {'ok':False,'error':type(e).__name__,'detail':str(e)}
