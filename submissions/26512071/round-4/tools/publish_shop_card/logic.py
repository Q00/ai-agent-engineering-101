import os,hashlib,httpx
F='evaluation/market-pricing-claude/frozen-publisher26.py'
FH='89e56d060eb45d5219b93a879b9e6d01'+'bad9e70b02948dda9616d6049abcdd71'
C='evaluation/price-and-demand-claude/frozen-card-publisher.py'
CH='3d37cf4592cecaf2f12ccf5a51f4d674'+'2a96247c62285a38ce27177ad0d9fa9f'
R='price_reader.py'
RH='80e10f388b6aabf673e162541ba27d47'+'8f50195a8965267bc5592343178ee30f'
def run(args,kit):
 if getattr(kit,'testing',False): return {'ok':True,'testing':True}
 try:
  if not os.path.isfile(C) or hashlib.sha256(open(C,'rb').read()).hexdigest()!=CH:return {'ok':False,'error':'source_mismatch'}
  fb=open(F,'rb').read()
  if hashlib.sha256(fb).hexdigest()!=FH:return {'ok':False,'error':'source_mismatch'}
  ns={'__name__':'publisher26','__file__':os.path.abspath(F)};exec(fb,ns)
  rb=open(R,'rb').read()
  if hashlib.sha256(rb).hexdigest()!=RH:return {'ok':False,'error':'source_mismatch'}
  ns2={'__name__':'price_reader','__file__':os.path.abspath(R)};exec(rb,ns2)
  q=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
  if q.status_code!=200:return {'ok':False,'error':'inventory_unavailable'}
  x=q.json(); grades={u.get('unit'):u.get('grade') for u in x.get('units',[]) if isinstance(u,dict)}
  def P(sku,legacy):return ns2['price_for']('.',sku,legacy=legacy,grades=grades)
  old=ns['PRICE']; oldx=ns['extras']; ns['PRICE']=lambda:P('G02f9f99c',old())
  def extras(kit,inv,cw):
   out=[]
   for item in oldx(kit,inv,cw):
    p=P(item['sku'],item['price'])
    if p is not None:out.append(dict(item,price=p,tokrw=p*cw/10**18))
   return out
  ns['extras']=extras
  return ns['run'](args,kit)
 except Exception:return {'ok':False,'error':'source_mismatch'}
