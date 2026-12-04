def test(run,kit):
 import tempfile,os,sqlite3,httpx,json,base64,hashlib,copy
 g=run.__globals__;oldpath=g['DB_PATH'];old=httpx.post
 enc=lambda x:base64.urlsafe_b64encode(json.dumps(x,separators=(',',':')).encode()).decode().rstrip('=')
 canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
 p={'id':'i','shop':'s','shop_url':kit.shop_url,'item':'s','price':300,'task':'t','unit':'u','currency':'credits'};jwt=enc({'alg':'EIP191'})+'.'+enc(p)+'.sig';h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=');oc={'x':1};op={'x':2}
 c={'vct':'mandate.checkout.1','order':'o','open_mandate':hashlib.sha256(canon(oc)).hexdigest(),'checkout_jwt':jwt,'checkout_hash':h};pm={'vct':'mandate.payment.1','order':'o','open_mandate':hashlib.sha256(canon(op)).hexdigest(),'payee':kit.shop_url,'amount':300,'currency':'credits','checkout_hash':h,'tx_hash':'0x'+'1'*64,'fee_tx_hash':'0x'+'2'*64}
 b={'order':{'id':'o','mandates':{'checkout':{'mandate':oc},'payment':{'mandate':op}}},'checkout_jwt':jwt,'checkout_mandate':{'mandate':c,'sig':'s'},'payment_mandate':{'mandate':pm,'sig':'s'}}
 class R:
  status_code=200
  def json(self):return {'settled':True}
 with tempfile.TemporaryDirectory() as d:
  def seed(path):
   g['DB_PATH']=os.path.join(d,path);db=sqlite3.connect(g['DB_PATH']);db.execute('CREATE TABLE reservations (unit TEXT PRIMARY KEY, sku TEXT, price INTEGER, state TEXT, jwt TEXT)');db.execute('INSERT INTO reservations VALUES (?,?,?,?,?)',('u','s',300,'issued',jwt));db.commit();db.close()
  try:
   seed('a');calls=[];httpx.post=lambda *a,**k:(calls.append(1) or R())
   assert not run({'body':b},kit)['ok']
   for field,value in [('amount',301),('checkout_hash','bad'),('tx_hash','bad'),('fee_tx_hash','0x'+'1'*64)]:
    bad=copy.deepcopy(b);bad['payment_mandate']['mandate'][field]=value;assert not run({'operator_approval':'approved','body':bad},kit)['ok']
   assert not calls
   assert run({'operator_approval':'approved','body':b},kit)['ok'] and len(calls)==1
   assert not run({'operator_approval':'approved','body':b},kit)['ok'] and len(calls)==1
   seed('b');httpx.post=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('timeout'))
   assert not run({'operator_approval':'approved','body':b},kit)['ok']
   db=sqlite3.connect(g['DB_PATH']);assert db.execute('SELECT state FROM reservations').fetchone()[0]=='settling';db.close()
   httpx.post=lambda *a,**k:(calls.append(1) or R());assert not run({'operator_approval':'approved','body':b},kit)['ok'] and len(calls)==1
  finally:g['DB_PATH']=oldpath;httpx.post=old
