def test(run,kit):
 import tempfile,os,time,httpx
 g=run.__globals__; oldpath=g['DB_PATH']; oldget=httpx.get; oldsign=kit.sign_jwt
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'unit':'u1','sku':'A','kind':'food','expires_at':time.time()+3600}]}
 with tempfile.TemporaryDirectory() as d:
  g['DB_PATH']=os.path.join(d,'test.sqlite'); httpx.get=lambda *a,**k:R()
  try:
   a={'action':'issue','unit':'u1','sku':'A','price':300}
   assert not run(a,kit)['ok']
   a['operator_approval']='approved'
   assert not run(dict(a,sku='wrong'),kit)['ok']
   kit.sign_jwt=lambda payload,role:'signed-token'
   first=run(a,kit); assert first['ok'] and first['checkout_jwt']=='signed-token'
   httpx.get=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('inventory unavailable'))
   repeat=run(a,kit); assert not repeat['ok'] and 'checkout_jwt' not in repeat
   assert not run(dict(a,price=301),kit)['ok']
   assert run({'action':'status'},kit)['reservations'][0]['state']=='issued'
   g['DB_PATH']=os.path.join(d,'pending.sqlite'); httpx.get=lambda *a,**k:R()
   def fail(*a,**k): raise RuntimeError('sign failure')
   kit.sign_jwt=fail; assert not run(a,kit)['ok']
   assert run({'action':'status'},kit)['reservations'][0]['state']=='pending'
   kit.sign_jwt=lambda *a:'signed-token'; assert not run(a,kit)['ok']
  finally: g['DB_PATH']=oldpath; httpx.get=oldget; kit.sign_jwt=oldsign
