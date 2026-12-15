import io,json,hashlib
class K: testing=True
def test(run,kit):
 assert run({},K())=={'state':'rejected','reason':'testing_not_allowed'}
 g=run.__globals__;gate=g['GATE']; oldopen=g.get('open'); oldhash=g['DH']; calls=[]
 code=b"def released(root):\n return True\ndef honor(root,task,u,price,requested,now):\n return requested\n"
 def fake(path,*a,**kw):
  calls.append(path)
  if path=='kimchi_checkout_state_v1.json':return io.StringIO(json.dumps({'reservations':{'old':{'jwt':'existing'}}}))
  if path=='discount_quote.py':return io.BytesIO(code)
  raise FileNotFoundError(path)
 try:
  g['open']=fake;g['DH']=hashlib.sha256(code).hexdigest()
  assert gate({},100,{'task_id':'old','data':{'price':90}},None)==100
  assert 'discount_quote.py' not in calls
  assert gate({},100,{'task_id':'new','data':{'price':90}},None)==90
  assert gate({},100,{'task_id':'new','data':{'price':True}},None)==100
  g['DH']='wrong';assert gate({},100,{'task_id':'new','data':{'price':90}},None)==100
 finally:
  g['DH']=oldhash
  if oldopen is None:del g['open']
  else:g['open']=oldopen
