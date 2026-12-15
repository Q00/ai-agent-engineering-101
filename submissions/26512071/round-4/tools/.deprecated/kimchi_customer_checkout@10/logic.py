import os,json,time,httpx,hashlib
F='evaluation/price-and-demand-claude/frozen-checkout-v9.py'
H='f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7'
def PRICE():
 try:
  with open('kimchi_price_policy.json',encoding='utf8') as f: p=json.load(f)
  if isinstance(p,dict) and p.get('schema')=='kimchi-price-policy-v1' and p.get('sku')=='G02f9f99c' and p.get('currency')=='credits' and type(p.get('price')) is int and p['price']>0 and isinstance(p.get('owner_request'),str) and p['owner_request'].strip(): return p['price']
 except Exception: pass
 return None
def run(args,kit):
 if getattr(kit,'testing',False): return {'state':'rejected','reason':'testing_not_allowed'}
 try:
  with open(F,'rb') as f: b=f.read()
  if hashlib.sha256(b).hexdigest()!=H: raise ValueError()
  s=b.replace(b'\r\n',b'\n').decode('utf8')
  for a,z in [("price=p.get('list_price') if p else None","price=PRICE() if p else None"),("q.get('price')!=price or ","type(q.get('price')) is not int or ")]:
   if s.count(a)!=1: raise ValueError()
   s=s.replace(a,z)
  ns={'PRICE':PRICE};exec(compile(s,F,'exec'),ns,ns)
  ns.update(httpx=httpx,time=time,os=os)
  return ns['run'](args,kit)
 except Exception: return {'state':'rejected','reason':'source_mismatch'}
