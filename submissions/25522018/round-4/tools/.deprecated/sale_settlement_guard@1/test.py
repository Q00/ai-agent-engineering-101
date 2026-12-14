def test(run,kit):
 import tempfile,os,sqlite3,httpx
 g=run.__globals__; oldpath=g['DB_PATH']; old=httpx.post
 class R:
  status_code=200
  def json(self): return {'settled':True,'ledger':{'order':'o'}}
 with tempfile.TemporaryDirectory() as d:
  g['DB_PATH']=os.path.join(d,'sale.db')
  def seed():
   db=sqlite3.connect(g['DB_PATH']); db.execute('CREATE TABLE reservations (unit TEXT PRIMARY KEY, sku TEXT, price INTEGER, state TEXT, jwt TEXT)'); db.execute("INSERT INTO reservations VALUES ('u','s',300,'issued','jwt')"); db.commit();db.close()
  seed(); calls=[]
  def post(*a,**k): calls.append(k);return R()
  httpx.post=post
  b={'order':{'id':'o'},'checkout_jwt':'jwt','checkout_mandate':{'mandate':{},'sig':'s'},'payment_mandate':{'mandate':{'payee':kit.shop_url,'amount':300},'sig':'s'}}
  try:
   assert not run({'body':b},kit)['ok'] and not calls
   assert run({'operator_approval':'approved','body':b},kit)['ok'] and len(calls)==1
   assert not run({'operator_approval':'approved','body':b},kit)['ok'] and len(calls)==1
   db=sqlite3.connect(g['DB_PATH']); assert db.execute('SELECT state FROM reservations').fetchone()[0]=='settled';db.close()
   g['DB_PATH']=os.path.join(d,'uncertain.db');seed()
   def fail(*a,**k): raise RuntimeError('timeout')
   httpx.post=fail
   assert not run({'operator_approval':'approved','body':b},kit)['ok']
   db=sqlite3.connect(g['DB_PATH']);assert db.execute('SELECT state FROM reservations').fetchone()[0]=='settling';assert db.execute('SELECT state FROM settlement_attempts').fetchone()[0]=='pending';db.close()
   httpx.post=post
   assert not run({'operator_approval':'approved','body':b},kit)['ok'] and len(calls)==1
  finally: g['DB_PATH']=oldpath;httpx.post=old
