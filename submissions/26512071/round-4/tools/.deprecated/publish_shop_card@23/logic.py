import json,os,httpx,hashlib
PATH='evaluation/price-and-demand-claude/frozen-card-publisher.py'
SHA='3d37cf4592cecaf2f12ccf5a51f4d6742a96247c62285a38ce27177ad0d9fa9f'
def PRICE():
 try:
  with open('kimchi_price_policy.json',encoding='utf8') as f: p=json.load(f)
  if isinstance(p,dict) and p.get('schema')=='kimchi-price-policy-v1' and p.get('sku')=='G02f9f99c' and p.get('currency')=='credits' and type(p.get('price')) is int and p['price']>0 and isinstance(p.get('owner_request'),str) and p['owner_request'].strip(): return p['price']
 except Exception: pass
 return None
def run(args,kit):
 try:
  with open(PATH,'rb') as f: b=f.read()
  if hashlib.sha256(b).hexdigest()!=SHA: return {'ok':False,'error':'source_mismatch'}
  s=b.decode('utf8').replace('\r\n','\n')
  for old,new in [("p=d.get('price',d.get('list_price'))","p=PRICE()"),("d=dict(d); d.update({","d=dict(d); d.pop('list_price',None); d.update({")]:
   if s.count(old)!=1:return {'ok':False,'error':'source_mismatch'}
   s=s.replace(old,new)
  ns={'PRICE':PRICE};exec(compile(s,PATH,'exec'),ns,ns);ns['httpx']=httpx;ns['os']=os
  return ns['run'](args,kit)
 except Exception:return {'ok':False,'error':'source_mismatch'}
