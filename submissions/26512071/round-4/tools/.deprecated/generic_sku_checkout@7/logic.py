import os,json,re,hashlib,math,time,httpx
SOURCE='evaluation/price-and-demand-claude/frozen-checkout-v9.py'
EXPECTED='f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7'
RH='80e10f388b6aabf673e162541ba27d47'+'8f50195a8965267bc5592343178ee30f'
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
 try:
  with open(path,encoding='utf8') as f: st=json.load(f)
  old=st['reservations'].get(args.get('task_id'))
  if isinstance(old,dict) and old.get('jwt') and type(old.get('payload',{}).get('price')) is int:return old['payload']['price']
  b=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  if b.status_code!=200:return None
  with open('price_reader.py','rb') as f:b=f.read()
  if hashlib.sha256(b).hexdigest()!=RH:return None
  ns={'__name__':'price_reader','__file__':os.path.abspath('price_reader.py')};exec(compile(b,'price_reader.py','exec'),ns,ns)
  grades={u.get('unit'):u.get('grade') for u in b.json().get('units',[]) if isinstance(u,dict)}
  return ns['price_for']('.',sku,legacy=legacy,grades=grades)
 except Exception:return None
def run(args,kit):
 if getattr(kit,'testing',False):return fail('testing_not_allowed')
 return fail('activation_or_source_unavailable')
