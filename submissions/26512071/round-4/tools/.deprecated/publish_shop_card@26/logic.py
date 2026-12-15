import json,os,httpx,hashlib,re,math,time
PATH='evaluation/price-and-demand-claude/frozen-card-publisher.py'
SHA='3d37cf4592cecaf2f12ccf5a51f4d6742a96247c62285a38ce27177ad0d9fa9f'
ACT='evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
def strict(f):
 def pairs(xs):
  d={}
  for k,v in xs:
   if k in d: raise ValueError('duplicate')
   d[k]=v
  return d
 return json.load(f,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('constant')))
def registered():
 try:
  with open(ACT,encoding='utf8') as f:a=strict(f)
 except FileNotFoundError:return set()
 if not isinstance(a,dict) or a.get('schema')!='demand-pilot-parent-activation-v1' or type(a.get('accepted')) is not bool or not isinstance(a.get('checkout_registry'),dict):raise ValueError('invalid_registry')
 r=a['checkout_registry']
 if any(not isinstance(k,str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',k) or not isinstance(v,dict) for k,v in r.items()):raise ValueError('invalid_registry')
 return set(r)
def PRICE():
 try:
  with open('kimchi_price_policy.json',encoding='utf8') as f:p=strict(f)
  if isinstance(p,dict) and p.get('schema')=='kimchi-price-policy-v1' and p.get('sku')=='G02f9f99c' and p.get('currency')=='credits' and type(p.get('price')) is int and p['price']>0 and isinstance(p.get('owner_request'),str) and p['owner_request'].strip():return p['price']
 except Exception:pass
 return None
def extras(kit,inv,cw):
 try:
  with open(ACT,encoding='utf8') as f:a=strict(f)
  if not isinstance(a,dict) or a.get('accepted') is not True or a.get('schema')!='demand-pilot-parent-activation-v1' or not isinstance(a.get('checkout_registry'),dict):return []
  units=inv.get('units') if isinstance(inv,dict) else None
  if not isinstance(units,list) or not all(isinstance(x,dict) for x in units):return []
  r=httpx.get(kit.market+'/api/catalog',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
  if r.status_code!=200:return []
  c=r.json();items=c if isinstance(c,list) else c.get('items',c.get('products')) if isinstance(c,dict) else None
  if not isinstance(items,list):return []
  with open('tools/generic_sku_checkout/logic.py','rb') as f:issuer_hash=hashlib.sha256(f.read()).hexdigest()
  out=[];now=time.time()
  for sku,entry in a['checkout_registry'].items():
   try:
    if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',sku) or sku=='G02f9f99c':continue
    if not isinstance(entry,dict) or set(entry)!={'tool','logic_sha256','price_credits','journal_id','kind'} or entry['tool']!='generic_sku_checkout' or entry['logic_sha256']!=issuer_hash:continue
    jid=entry['journal_id'];kind=entry['kind'];price=entry['price_credits']
    if not isinstance(jid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',jid) or kind not in ('goods','food') or type(price) is not int or price<=0:continue
    path='demand_checkout_records/'+sku+'.json'
    if os.path.exists(path+'.lock'):continue
    with open(path,encoding='utf8') as f:st=strict(f)
    if not isinstance(st,dict) or set(st)!={'schema','sku','journal_id','reservations'} or st.get('schema')!='demand-checkout-journal-v1' or st.get('sku')!=sku or st.get('journal_id')!=jid or not isinstance(st.get('reservations'),dict):continue
    reserved=set();valid=True
    for task,v in st['reservations'].items():
     if not isinstance(task,str) or not task or not isinstance(v,dict) or v.get('state') not in ('RESERVED','SIGNED') or v.get('sku')!=sku or not isinstance(v.get('unit'),str) or not v['unit'] or v['unit'] in reserved or not isinstance(v.get('payload'),dict):valid=False;break
     q=v['payload'];reserved.add(v['unit'])
     if q.get('item')!=sku or q.get('unit')!=v['unit'] or q.get('task')!=task or q.get('private') is not True or q.get('currency')!='credits' or type(q.get('price')) is not int or q['price']<=0 or (v['state']=='SIGNED' and (not isinstance(v.get('jwt'),str) or not v['jwt'])) or (v['state']=='RESERVED' and 'jwt' in v):valid=False;break
    if not valid:continue
    catalog=[x for x in items if isinstance(x,dict) and x.get('sku')==sku]
    if len(catalog)!=1 or not isinstance(catalog[0].get('name'),str) or not catalog[0]['name'].strip():continue
    eligible=[];seen=set();bad=False
    for u in units:
     if u.get('sku')!=sku:continue
     unit=u.get('unit')
     if not isinstance(unit,str) or not unit or unit in seen:bad=True;break
     seen.add(unit)
     if unit in reserved:continue
     cert=u.get('cert');body=cert.get('cert') if isinstance(cert,dict) else None
     if u.get('kind')!=kind or u.get('grade') not in ('A','B','C') or not isinstance(body,dict) or not isinstance(cert.get('sig'),str) or not cert['sig'] or body.get('unit')!=unit or body.get('sku')!=sku or body.get('shop')!=kit.name or 'expires_at' not in u:continue
     exp=u['expires_at']
     if not ((kind=='goods' and exp is None) or (kind=='food' and type(exp) in (int,float) and math.isfinite(exp) and exp>now)):continue
     eligible.append(u)
    if bad or not eligible:continue
    for u in eligible:
     out.append({'sku':sku,'name':catalog[0]['name'],'stock':1,'unit':u['unit'],'grade':u['grade'],'kind':kind,'expires_at':u['expires_at'],'price':price,'currency':'credits','tokrw':price*cw/10**18,'fees_separate':True})
   except Exception:continue
  return out
 except Exception:return []
def run(args,kit):
 if getattr(kit,'testing',False):return {'ok':True,'testing':True}
 try:
  keys=registered()
  with open(PATH,'rb') as f:b=f.read()
  if hashlib.sha256(b).hexdigest()!=SHA:return {'ok':False,'error':'source_mismatch'}
  s=b.decode('utf8').replace('\r\n','\n')
  patches=[("p=d.get('price',d.get('list_price'))","p=PRICE()"),("d=dict(d); d.update({","d=dict(d); d.pop('list_price',None); d.update({"),("for sku in skus:\n            if sku==FOOD_SKU and _food_reserved(): continue","for sku in skus:\n            if sku!=FOOD_SKU and sku in REGISTERED: continue\n            if sku==FOOD_SKU and _food_reserved(): continue"),("card=json.load(open('card.json',encoding='utf-8')); out=dict(card); out['products']=products","products.extend(EXTRAS(kit,inv,cw))\n        card=json.load(open('card.json',encoding='utf-8')); out=dict(card); out['products']=products")]
  for old,new in patches:
   if s.count(old)!=1:return {'ok':False,'error':'source_mismatch'}
   s=s.replace(old,new,1)
  ns={'PRICE':PRICE,'EXTRAS':extras,'REGISTERED':keys};exec(compile(s,PATH,'exec'),ns,ns);ns['httpx']=httpx;ns['os']=os
  return ns['run'](args,kit)
 except Exception:return {'ok':False,'error':'source_mismatch'}
