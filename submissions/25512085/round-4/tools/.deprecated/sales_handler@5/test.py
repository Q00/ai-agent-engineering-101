import io,json
class Resp:
 def raise_for_status(self):pass
 def json(self):return {'units':[{'unit':'u1','sku':'G006670f7','grade':'B','cost':4469,'list_price':10400,'expires_at':1800000000}]}
class H:
 def get(self,*a,**k):return Resp()
class K:
 market='https://market.ourolabs.ai';name='온종일마트';shop_url='x';testing=True
 def token(self,x):return 't'
 def sign_jwt(self,x,y):return 'jwt'
def test(run,kit):
 g=run.__globals__; oh=g.get('httpx'); oo=g.get('open');
 files={'policy.json':json.dumps({'target_margin_pct':18,'min_margin_pct':6}),'reserved_units.json':'{}'}
 class F(io.StringIO):
  def __init__(self,n,m='r',*a,**k):self.n=n;self.m=m;super().__init__(files.get(n,''))
  def close(self):
   if 'w' in self.m:files[self.n]=self.getvalue()
 def op(n,m='r',*a,**k):return F(n,m)
 g['httpx']=H();g['open']=op
 try:
  r=run({'text':'G006670f7 B등급 10,400원','task_id':'t'},K());assert r['state']=='completed' and r['data']['grade']=='B';assert 'u1' in json.loads(files['reserved_units.json'])
 finally:g['httpx']=oh;g['open']=oo
