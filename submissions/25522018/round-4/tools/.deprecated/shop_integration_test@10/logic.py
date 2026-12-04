def run(args,kit):
 if not kit.testing:return {'ok':False,'error':'sandbox only; live execution prohibited'}
 import importlib.util,httpx,tempfile,os,json,base64,hashlib,sqlite3
 def load(n):
  s=importlib.util.spec_from_file_location('integration_'+n,'tools/'+n+'/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 front=load('shop_front');guard=load('sale_checkout_guard');settle=load('sale_settlement_guard')
 enc=lambda b:base64.urlsafe_b64encode(b).decode().rstrip('=')
 canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
 class K:
  market='https://mock.invalid';name='mock';shop_url='https://mock.invalid/shop'
  def token(self,r):assert r=='shop';return 'token'
  def sign_jwt(self,p,r):assert r=='shop';return enc(canon({'alg':'EIP191'}))+'.'+enc(canon(p))+'.signature'
 k=K();state={'units':[],'fail':False,'status':200,'posts':0}
 class R:
  def __init__(self,v,status=200):self.v=v;self.status_code=status
  def raise_for_status(self):
   if state['fail']:raise RuntimeError('offline')
  def json(self):return self.v
 def get(url,**kw):
  if url.endswith('/api/catalog'):return R([{'sku':'S','name':'Test'},{'sku':'T','name':'Other'}])
  assert url.endswith('/api/inventory') and kw['headers']['authorization']=='Bearer token'
  return R({'units':state['units']})
 def post(url,**kw):
  assert url==k.market+'/api/settle' and kw['headers']['authorization']=='Bearer token'
  state['posts']+=1;return R({'settled':True} if state['status']==200 else {'error':'unavailable'},state['status'])
 oldget=httpx.get;oldpost=httpx.post
 try:
  httpx.get=get;httpx.post=post
  a={'data':{'sku':'S','quantity':1}}
  assert front.run(a,k)['data']['items'][0]['available_units']==0
  state['units']=[{'unit':'u','sku':'S','kind':'goods','expires_at':None}]
  assert 'data' not in front.run(a,k)
  assert front.run({'data':{'sku':'T','quantity':1}},k)['data']['items'][0]['available_units']==0
  assert 'data' not in front.run({'data':{'sku':'S','quantity':True}},k)
  assert 'data' not in front.run({'data':{'sku':'unknown','quantity':1}},k)
  state['units'].append(dict(state['units'][0]));assert 'data' not in front.run(a,k)
  state['fail']=True;assert 'data' not in front.run(a,k);state['fail']=False
  with tempfile.TemporaryDirectory() as d:
   guard.DB_PATH=settle.DB_PATH=os.path.join(d,'guard.db')
   issue={'action':'issue','unit':'u','sku':'S','price':500}
   assert not guard.run(issue,k)['ok']
   assert not guard.run(dict(issue,operator_approval='approved'),k)['ok']
   state['units']=[{'unit':'u','sku':'S','kind':'goods','expires_at':None}]
   issued=guard.run(dict(issue,operator_approval='approved'),k);assert issued['ok']
   jwt=issued['checkout_jwt'];h=enc(hashlib.sha256(jwt.encode()).digest());oc={'x':1};op={'x':2}
   c={'vct':'mandate.checkout.1','order':'o','open_mandate':hashlib.sha256(canon(oc)).hexdigest(),'checkout_jwt':jwt,'checkout_hash':h}
   p={'vct':'mandate.payment.1','order':'o','open_mandate':hashlib.sha256(canon(op)).hexdigest(),'payee':k.shop_url,'amount':500,'currency':'credits','checkout_hash':h,'tx_hash':'0x'+'1'*64,'fee_tx_hash':'0x'+'2'*64}
   body={'order':{'id':'o','mandates':{'checkout':{'mandate':oc},'payment':{'mandate':op}}},'checkout_jwt':jwt,'checkout_mandate':{'mandate':c,'sig':'mock'},'payment_mandate':{'mandate':p,'sig':'mock'}}
   assert not settle.run({'body':body},k)['ok'] and state['posts']==0
   p['amount']=501;assert not settle.run({'operator_approval':'approved','body':body},k)['ok'] and state['posts']==0;p['amount']=500
   state['status']=503;assert not settle.run({'operator_approval':'approved','body':body},k)['ok'] and state['posts']==1
   assert not settle.run({'operator_approval':'approved','body':body},k)['ok'] and state['posts']==1
   assert guard.run({'action':'status'},k)['reservations'][0]['state']=='settling'
   guard.DB_PATH=settle.DB_PATH=os.path.join(d,'success.db');state['status']=200
   issued=guard.run(dict(issue,operator_approval='approved'),k);assert issued['ok']
   jwt=issued['checkout_jwt'];h=enc(hashlib.sha256(jwt.encode()).digest());body['checkout_jwt']=jwt;c['checkout_jwt']=jwt;c['checkout_hash']=h;p['checkout_hash']=h
   assert settle.run({'operator_approval':'approved','body':body},k)['ok']
   assert guard.run({'action':'status'},k)['reservations'][0]['state']=='settled'
   assert not guard.run(dict(issue,operator_approval='approved'),k)['ok']
  return {'ok':True,'scope':'mock only; no real signatures, transactions, A2A transport, clearing, restart, or live shared-path validation','checks':['zero stock','owned stock fails closed','unowned product','invalid quantity','unknown product','duplicate units','network failure','checkout approval and stock','settlement approval and binding','503 lock','confirmed state and duplicate prevention']}
 finally:httpx.get=oldget;httpx.post=oldpost
