import io,json,builtins
class Resp:
 def __init__(s,o):s.o=o
 def raise_for_status(s):pass
 def json(s):return s.o
class H:
 def __init__(s,o):s.o=o
 def get(s,*a,**k):return Resp(s.o)
class K:
 market='https://market.ourolabs.ai';name='온종일마트';shop_url='x';testing=True
 def token(s,r):return 't'
 def sign_jwt(s,p,r):s.n=getattr(s,'n',0)+1;return 'j'
def test(run,kit):
 g=run.__globals__;oldh=g.get('httpx');oldopen=g.get('open',None);hadopen='open' in g;oldtime=g.get('time')
 g['open']=lambda *a,**k:io.StringIO(json.dumps({'target_margin_pct':18,'min_margin_pct':6}))
 g['httpx']=H({'units':[{'sku':'A','grade':'A','cost':100,'category':'food'},{'sku':'B','grade':'B','cost':100,'category':'food'},{'sku':'C','grade':'C','cost':100,'category':'food'},{'sku':'Y','grade':'B','cost':100,'category':'tool'}],'catalog':[{'sku':'X','category':'food'},{'sku':'Y','category':'tool'}]})
 try:
  k=K();assert run({'data':{'sku':'A','min_grade':'B'}},k)['state']=='completed';assert run({'data':{'sku':'B','min_grade':'B'}},k)['state']=='completed';assert run({'data':{'sku':'C','min_grade':'B'}},k).get('data') is None;assert run({'data':{'sku':'A','min_grade':'Z'}},k)['state']=='input_required';k.n=0;r=run({'data':{'sku':'X','min_grade':'B'}},k);assert r['state']=='input_required' and k.n==0 and 'Y' not in r['reply'];r=run({'data':{'sku':'NOPE'}},k);assert r['state']=='input_required' and k.n==0;r=run({'data':{'sku':'X','acceptable':'A'}},k);assert r['state']=='input_required'
 finally:
  if oldh is None:g.pop('httpx',None)
  else:g['httpx']=oldh
  if hadopen:g['open']=oldopen
  else:g.pop('open',None)
  if oldtime is None:g.pop('time',None)
  else:g['time']=oldtime
