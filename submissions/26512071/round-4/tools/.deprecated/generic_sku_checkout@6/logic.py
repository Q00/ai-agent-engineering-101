import os,json,re,hashlib,math,time,httpx
SOURCE='evaluation/price-and-demand-claude/frozen-checkout-v9.py'
EXPECTED='f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7'
SCHEMA='demand-checkout-journal-v1'
def fail(r): return {'state':'rejected','reason':r}
def strict(f):
 def pairs(p):
  d={}
  for k,v in p:
   if k in d: raise ValueError('duplicate')
   d[k]=v
  return d
 return json.load(f,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('constant')))
def P(args,kit,sku,path,legacy):
 old=None
 try:
  with open(path,encoding='utf8') as f: st=json.load(f)
  old=st['reservations'].get(args.get('task_id'))
 except Exception:
  old=None
 if isinstance(old,dict) and old.get('jwt') and type(old.get('payload',{}).get('price')) is int:
  return old['payload']['price']
 try:
  b=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  if b.status_code!=200:return None
  r=b.json(); grades={u.get('unit'):u.get('grade') for u in r.get('units',[]) if isinstance(u,dict)}
  with open('price_reader.py','rb') as f: b=f.read()
  if hashlib.sha256(b).hexdigest()!='80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30':return None
  ns2={'__name__':'price_reader','__file__':os.path.abspath('price_reader.py')}
  exec(compile(b,'price_reader.py','exec'),ns2,ns2)
  return ns2['price_for']('.',sku,legacy=legacy,grades=grades)
 except Exception:return None
def run(args,kit):
 if getattr(kit,'testing',False): return fail('testing_not_allowed')
 try:
  if not isinstance(args,dict) or not isinstance(args.get('data'),dict):return fail('invalid_args')
  sku=args['data'].get('sku')
  if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',sku) or sku=='G02f9f99c':return fail('invalid_sku')
  with open('evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json',encoding='utf8') as f:a=strict(f)
  if not isinstance(a,dict) or a.get('accepted') is not True or not isinstance(a.get('checkout_registry'),dict):return fail('activation_required')
  r=a['checkout_registry'].get(sku)
  if not isinstance(r,dict) or set(r)!={'tool','logic_sha256','price_credits','journal_id','kind'}:return fail('registry_invalid')
  with open('tools/generic_sku_checkout/logic.py','rb') as f:ownhash=hashlib.sha256(f.read()).hexdigest()
  if r['tool']!='generic_sku_checkout' or r['logic_sha256']!=ownhash:return fail('registry_invalid')
  jid=r['journal_id'];kind=r['kind'];legacy=r['price_credits']
  if not isinstance(jid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',jid) or kind not in ('goods','food') or type(legacy) is not int or legacy<=0:return fail('registry_invalid')
  path='demand_checkout_records/'+sku+'.json'
  price=P(args,kit,sku,path,legacy)
  if price is None:return fail('price_unavailable')
  with open(SOURCE,'rb') as f:b=f.read()
  if hashlib.sha256(b).hexdigest()!=EXPECTED:return fail('source_mismatch')
  s=b.decode('utf8').replace('\r\n','\n')
  patches=[("SKU='G02f9f99c';SCHEMA='kimchi-checkout-v1'","SKU=CONFIG_SKU;SCHEMA='demand-checkout-journal-v1'"),("path='kimchi_checkout_state_v1.json';lock=path+'.lock';got=False","path=CONFIG_PATH;lock=path+'.lock';got=False"),("with open(path,encoding='utf8') as f:st=json.load(f)\n   if st.get('schema')!=SCHEMA or not isinstance(st.get('reservations'),dict):return fail('corrupt_state')\n  else:st={'schema':SCHEMA,'reservations':{}}","with open(path,encoding='utf8') as f:st=STRICT(f)\n   if not VALID(st):return fail('corrupt_state')\n  else:return fail('missing_state')"),("price=p.get('list_price') if p else None","price=CONFIG_PRICE if p else None"),("isinstance(x.get('expires_at'),(int,float)) and x['expires_at']>now","EXPIRY(x,now)"),("if life is not None and life*3600>u['expires_at']-now:return fail('invalid_use_within_hours')","if life is not None and u['expires_at'] is not None and life*3600>u['expires_at']-now:return fail('invalid_use_within_hours')")]
  for old,new in patches:
   if s.count(old)!=1:return fail('source_mismatch')
   s=s.replace(old,new,1)
  def valid(st):
   if not isinstance(st,dict) or set(st)!={'schema','sku','journal_id','reservations'} or st.get('schema')!=SCHEMA or st.get('sku')!=sku or st.get('journal_id')!=jid or not isinstance(st.get('reservations'),dict):return False
   units=set()
   for task,v in st['reservations'].items():
    if not isinstance(task,str) or not task or not isinstance(v,dict) or v.get('state') not in ('RESERVED','SIGNED') or v.get('sku')!=sku or not isinstance(v.get('unit'),str) or not v['unit'] or v['unit'] in units or not isinstance(v.get('payload'),dict):return False
    q=v['payload'];units.add(v['unit'])
    if q.get('item')!=sku or q.get('unit')!=v['unit'] or q.get('task')!=task or q.get('private') is not True or q.get('currency')!='credits' or type(q.get('price')) is not int or q['price']<=0:return False
    if v['state']=='SIGNED' and (not isinstance(v.get('jwt'),str) or not v['jwt']):return False
    if v['state']=='RESERVED' and 'jwt' in v:return False
   return True
  def expiry(u,now):
   if u.get('kind')!=kind or 'expires_at' not in u:return False
   x=u['expires_at']
   return (kind=='goods' and x is None) or (kind=='food' and type(x) in (int,float) and math.isfinite(x) and x>now)
  ns={'CONFIG_SKU':sku,'CONFIG_PATH':path,'CONFIG_PRICE':price,'STRICT':strict,'VALID':valid,'EXPIRY':expiry}
  exec(compile(s,SOURCE,'exec'),ns,ns);ns.update(httpx=httpx,time=time,os=os)
  return ns['run'](args,kit)
 except Exception:return fail('activation_or_source_unavailable')
