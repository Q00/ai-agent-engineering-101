def run(args,kit):
 if not kit.testing:return {'ok':False,'error':'sandbox only; live execution prohibited'}
 import importlib.util,httpx,time
 def load(n):
  s=importlib.util.spec_from_file_location('integration_'+n,'tools/'+n+'/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m.run
 front,checkout,settle=[load(n) for n in ('shop_front','shop_checkout','shop_settle')]
 class K:
  market='https://mock.invalid';name='mock';shop_url='https://mock.invalid/shop'
  def token(self,r):assert r=='shop';return 'token'
  def sign_jwt(self,p,r):assert r=='shop' and p['unit']=='u' and p['price']==500;return 'signed'
 k=K();state={'units':[{'unit':'u','sku':'S','kind':'food','expires_at':time.time()+3600}],'status':200,'result':{'settled':True}};calls=[]
 class R:
  def __init__(self,v,status=200):self.v=v;self.status_code=status
  def json(self):return self.v
  def raise_for_status(self):
   if self.status_code>=400:raise RuntimeError('HTTP failure')
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R([{'sku':'S','name':'Test'}])
  assert url.endswith('/api/inventory') and kw['headers']['authorization']=='Bearer token';return R({'units':state['units']})
 def post(url,**kw):
  assert url.endswith('/api/settle') and kw['headers']['authorization']=='Bearer token';calls.append(kw['json']);return R(state['result'],state['status'])
 oldget,oldpost=httpx.get,httpx.post
 try:
  httpx.get,httpx.post=get,post
  assert front({'data':{'sku':'S','quantity':1}},k)['data']['items'][0]['available_units']==1
  a={'unit':'u','sku':'S','price':500}
  assert not checkout(a,k)['ok']
  offer=checkout(dict(a,authorization='approved'),k);assert offer['ok']
  body={'order':{'id':'o'},'checkout_jwt':offer['checkout_jwt'],'checkout_mandate':{'mandate':{},'sig':'mock'},'payment_mandate':{'mandate':{},'sig':'mock'}}
  assert not settle({'body':body},k)['ok'] and not calls
  assert settle({'authorization':'approved','body':body},k)['ok'] and calls[-1]==body
  state['status']=503;assert settle({'authorization':'approved','body':body},k)['status']==503
  state['status']=200;state['result']={'settled':False};assert not settle({'authorization':'approved','body':body},k)['ok']
  state['units']=[];assert front({'data':{'sku':'S','quantity':1}},k)['data']['items'][0]['available_units']==0
  assert not checkout(dict(a,authorization='approved'),k)['ok']
  def offline(*a,**kw):raise RuntimeError('offline')
  httpx.get=offline;assert 'data' not in front({'data':{'sku':'S','quantity':1}},k);assert not checkout(dict(a,authorization='approved'),k)['ok']
  return {'ok':True,'scope':'mock only; no actual transaction','checks':['owned stock','authorization gate','checkout handoff','settled response','503','unconfirmed settlement','disappeared stock','network failure']}
 finally:httpx.get,httpx.post=oldget,oldpost
