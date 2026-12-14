def run(args,kit):
 if not kit.testing:return {'ok':False,'error':'sandbox only; live execution prohibited'}
 import importlib.util,httpx,time,tempfile,os,sqlite3,json,base64,hashlib,threading
 def load(n):
  s=importlib.util.spec_from_file_location('integration_'+n,'tools/'+n+'/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 front,guard,clearing=[load(n) for n in ('shop_front','sale_checkout_guard','sale_settlement_guard')]
 enc=lambda x:base64.urlsafe_b64encode(json.dumps(x,separators=(',',':')).encode()).decode().rstrip('=')
 canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
 class K:
  market='https://mock.invalid';name='mock';shop_url='https://mock.invalid/shop'
  def token(self,r):assert r=='shop';return 'token'
  def sign_jwt(self,p,r):assert r=='shop';return enc({'alg':'EIP191'})+'.'+enc(p)+'.mock_signature'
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
 def body(jwt):
  oc={'x':1};op={'x':2};h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
  c={'vct':'mandate.checkout.1','order':'o','open_mandate':hashlib.sha256(canon(oc)).hexdigest(),'checkout_jwt':jwt,'checkout_hash':h}
  p={'vct':'mandate.payment.1','order':'o','open_mandate':hashlib.sha256(canon(op)).hexdigest(),'payee':k.shop_url,'amount':500,'currency':'credits','checkout_hash':h,'tx_hash':'0x'+'1'*64,'fee_tx_hash':'0x'+'2'*64}
  return {'order':{'id':'o','mandates':{'checkout':{'mandate':oc},'payment':{'mandate':op}}},'checkout_jwt':jwt,'checkout_mandate':{'mandate':c,'sig':'mock'},'payment_mandate':{'mandate':p,'sig':'mock'}}
 oldget,oldpost=httpx.get,httpx.post
 try:
  httpx.get,httpx.post=get,post
  assert front.run({'data':{'sku':'S','quantity':1}},k)['data']['items'][0]['available_units']==1
  with tempfile.TemporaryDirectory() as d:
   a={'action':'issue','unit':'u','sku':'S','price':500,'operator_approval':'approved'}
   def issue(name):
    guard.DB_PATH=clearing.DB_PATH=os.path.join(d,name+'.db');res=guard.run(a,k);assert res['ok'],res;return body(res['checkout_jwt'])
   assert not guard.run(dict(a,operator_approval=''),k)['ok']
   b=issue('normal');assert not guard.run(a,k)['ok'];assert not clearing.run({'body':b},k)['ok'] and not calls
   bad=body(b['checkout_jwt']);bad['payment_mandate']['mandate']['amount']=501
   assert not clearing.run({'operator_approval':'approved','body':bad},k)['ok'] and not calls
   assert clearing.run({'operator_approval':'approved','body':b},k)['ok'];assert not clearing.run({'operator_approval':'approved','body':b},k)['ok'] and len(calls)==1
   assert guard.run({'action':'status'},k)['reservations'][0]['state']=='settled'
   b=issue('unknown');calls.clear()
   def lost(*x,**kw):calls.append(kw['json']);raise TimeoutError('lost response')
   httpx.post=lost;assert not clearing.run({'operator_approval':'approved','body':b},k)['ok'];httpx.post=post
   assert not clearing.run({'operator_approval':'approved','body':b},k)['ok'] and len(calls)==1
   db=sqlite3.connect(clearing.DB_PATH);assert db.execute('SELECT state FROM reservations').fetchone()[0]=='settling';assert db.execute('SELECT state FROM settlement_attempts').fetchone()[0]=='pending';db.close()
   b=issue('concurrent');calls.clear();entered=threading.Event();release=threading.Event();out=[]
   def slow(*x,**kw):
    calls.append(kw['json']);entered.set();assert release.wait(5);return R({'settled':True})
   httpx.post=slow;t=threading.Thread(target=lambda:out.append(clearing.run({'operator_approval':'approved','body':b},k)));t.start();assert entered.wait(5)
   second=clearing.run({'operator_approval':'approved','body':b},k);release.set();t.join(5);assert not t.is_alive() and not second['ok'] and len(calls)==1 and out[0]['ok']
   httpx.post=post;state['units']=[];assert front.run({'data':{'sku':'S','quantity':1}},k)['data']['items'][0]['available_units']==0
   guard.DB_PATH=os.path.join(d,'empty.db');assert not guard.run(a,k)['ok']
   def offline(*a,**kw):raise RuntimeError('offline')
   httpx.get=offline;assert 'data' not in front.run({'data':{'sku':'S','quantity':1}},k)
  return {'ok':True,'scope':'mock only; no actual signatures, official validation, transaction, Windows restart or live shared-path validation','checks':['owned stock','approval gates','JWT and mandate binding','shared DB issuance and settlement','duplicate lock','concurrent lock','lost response lock','disappeared stock','network failure']}
 finally:httpx.get,httpx.post=oldget,oldpost
