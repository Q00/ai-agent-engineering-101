def run(args,kit):
 if not kit.testing:return {'ok':False,'error':'sandbox only; live execution prohibited'}
 import importlib.util,httpx,time,tempfile,os,sqlite3,threading
 def load(n):
  s=importlib.util.spec_from_file_location('integration_'+n,'tools/'+n+'/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 front,checkout,settle,guard,clearing=[load(n) for n in ('shop_front','shop_checkout','shop_settle','sale_checkout_guard','sale_settlement_guard')]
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
  assert front.run({'data':{'sku':'S','quantity':1}},k)['data']['items'][0]['available_units']==1
  a={'unit':'u','sku':'S','price':500};assert not checkout.run(a,k)['ok']
  offer=checkout.run(dict(a,authorization='approved'),k);assert offer['ok']
  body={'order':{'id':'o'},'checkout_jwt':offer['checkout_jwt'],'checkout_mandate':{'mandate':{},'sig':'mock'},'payment_mandate':{'mandate':{},'sig':'mock'}}
  assert not settle.run({'body':body},k)['ok'] and not calls
  assert settle.run({'authorization':'approved','body':body},k)['ok'] and calls[-1]==body
  state['status']=503;assert settle.run({'authorization':'approved','body':body},k)['status']==503
  state['status']=200;state['result']={'settled':False};assert not settle.run({'authorization':'approved','body':body},k)['ok']
  state['units']=[];assert front.run({'data':{'sku':'S','quantity':1}},k)['data']['items'][0]['available_units']==0
  assert not checkout.run(dict(a,authorization='approved'),k)['ok']
  def offline(*a,**kw):raise RuntimeError('offline')
  httpx.get=offline;assert 'data' not in front.run({'data':{'sku':'S','quantity':1}},k);assert not checkout.run(dict(a,authorization='approved'),k)['ok']
  httpx.get=get;state['units']=[{'unit':'u','sku':'S','kind':'food','expires_at':time.time()+3600}];state['result']={'settled':True};calls.clear()
  with tempfile.TemporaryDirectory() as d:
   guard.DB_PATH=clearing.DB_PATH=os.path.join(d,'shared.db')
   offer=guard.run(dict(a,action='issue',operator_approval='approved'),k);assert offer['ok']
   state['units']=[];assert not guard.run(dict(a,action='issue',operator_approval='approved'),k)['ok'];state['units']=[{'unit':'u','sku':'S','kind':'food','expires_at':time.time()+3600}]
   body['checkout_jwt']=offer['checkout_jwt'];body['payment_mandate']['mandate']={'payee':k.shop_url,'amount':500}
   assert clearing.run({'operator_approval':'approved','body':body},k)['ok']
   assert not clearing.run({'operator_approval':'approved','body':body},k)['ok'] and len(calls)==1
   assert guard.run({'action':'status'},k)['reservations'][0]['state']=='settled'
   guard.DB_PATH=clearing.DB_PATH=os.path.join(d,'concurrent.db');calls.clear();assert guard.run(dict(a,action='issue',operator_approval='approved'),k)['ok']
   entered=threading.Event();release=threading.Event();out=[]
   def slow(*x,**kw):
    calls.append(kw['json']);entered.set();assert release.wait(5);return R({'settled':True})
   httpx.post=slow;t=threading.Thread(target=lambda:out.append(clearing.run({'operator_approval':'approved','body':body},k)));t.start();assert entered.wait(5)
   second=clearing.run({'operator_approval':'approved','body':body},k);release.set();t.join(5)
   assert not t.is_alive() and not second['ok'] and len(calls)==1 and out[0]['ok']
   guard.DB_PATH=clearing.DB_PATH=os.path.join(d,'unknown.db');calls.clear();httpx.post=post;assert guard.run(dict(a,action='issue',operator_approval='approved'),k)['ok']
   def lost(*x,**kw):calls.append(kw['json']);raise TimeoutError('lost response')
   httpx.post=lost;assert not clearing.run({'operator_approval':'approved','body':body},k)['ok'];httpx.post=post
   assert not clearing.run({'operator_approval':'approved','body':body},k)['ok'] and len(calls)==1
   db=sqlite3.connect(clearing.DB_PATH);assert db.execute('SELECT state FROM reservations').fetchone()[0]=='settling';assert db.execute('SELECT state FROM settlement_attempts').fetchone()[0]=='pending';db.close()
  return {'ok':True,'scope':'mock only; no actual signatures, official validation, transaction or live shared-path validation','checks':['owned stock','authorization gate','checkout handoff','settled response','503','unconfirmed settlement','disappeared stock','network failure','guarded shared DB issuance and settlement','duplicate lock','concurrent settlement lock','lost response lock','no reissue after inventory disappearance']}
 finally:httpx.get,httpx.post=oldget,oldpost
