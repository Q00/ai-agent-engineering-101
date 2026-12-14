def run(args,kit):
 if not kit.testing:return {'ok':False,'error':'sandbox only; live execution prohibited'}
 import importlib.util,httpx,tempfile,os
 def load(n):
  s=importlib.util.spec_from_file_location('integration_'+n,'tools/'+n+'/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 front=load('shop_front');guard=load('sale_checkout_guard')
 class K:
  market='https://mock.invalid';name='mock';shop_url='https://mock.invalid/shop'
  def token(self,r):assert r=='shop';return 'token'
  def sign_jwt(self,p,r):return 'mock.jwt.signature'
 k=K();state={'units':[],'fail':False}
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):
   if state['fail']:raise RuntimeError('offline')
  def json(self):return self.v
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R([{'sku':'S','name':'Test'},{'sku':'T','name':'Other'}])
  assert url.endswith('/api/inventory') and kw['headers']['authorization']=='Bearer token'
  return R({'units':state['units']})
 old=httpx.get
 try:
  httpx.get=get
  a={'data':{'sku':'S','quantity':1}}
  assert front.run(a,k)['data']['items'][0]['available_units']==0
  state['units']=[{'unit':'u','sku':'S'}]
  r=front.run(a,k);assert 'data' not in r and '검증되지' in r['reply']
  assert front.run({'data':{'sku':'T','quantity':1}},k)['data']['items'][0]['available_units']==0
  assert 'data' not in front.run({'data':{'sku':'S','quantity':True}},k)
  assert 'data' not in front.run({'data':{'sku':'unknown','quantity':1}},k)
  state['units'].append({'unit':'u','sku':'S'});assert 'data' not in front.run(a,k)
  state['fail']=True;assert 'data' not in front.run(a,k)
  state['fail']=False;state['units']=[]
  with tempfile.TemporaryDirectory() as d:
   guard.DB_PATH=os.path.join(d,'guard.db')
   issue={'action':'issue','unit':'u','sku':'S','price':500}
   assert not guard.run(issue,k)['ok']
   assert not guard.run(dict(issue,operator_approval='approved'),k)['ok']
  return {'ok':True,'scope':'mock only; no actual signatures, A2A transport, clearing, restart, or live shared-path validation','checks':['zero stock','owned stock fails closed','unowned product','invalid quantity','unknown product','duplicate units','network failure','checkout approval gate','checkout missing stock']}
 finally:httpx.get=old
