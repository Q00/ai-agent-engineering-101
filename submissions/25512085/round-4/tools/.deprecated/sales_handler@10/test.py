import io,json,time,builtins
class Resp:
 def raise_for_status(self):pass
 def json(self):return {'units':[{'unit':'u1','sku':'G013cad55','name':'실큰두부','grade':'C','cost':17805,'expires_at':time.time()+2400},{'unit':'u2','sku':'G013cad55','name':'실큰두부','grade':'C','cost':17667,'expires_at':time.time()+2500},{'unit':'u3','sku':'G013cad55','name':'실큰두부','grade':'C','cost':18482,'expires_at':time.time()+9000}]}
class H:
 def get(self,*a,**k):return Resp()
class K:
 market='https://market.ourolabs.ai';name='온종일마트';shop_url='x';testing=True
 def token(self,x):return 't'
 def sign_jwt(self,x,y):return 'jwt-'+x['unit']
def test(run,kit):
 g=run.__globals__; oh=g['httpx']; oo=builtins.open; files={'policy.json':json.dumps({'target_margin_pct':18,'min_margin_pct':6}),'reserved_units.json':'{}'}
 class F(io.StringIO):
  def __init__(self,n,m='r',*a,**k):self.n=n;self.m=m;super().__init__(files.get(n,''))
  def close(self):
   if 'w' in self.m:files[self.n]=self.getvalue()
 def op(n,m='r',*a,**k):return F(n,m)
 g['httpx']=H();builtins.open=op
 try:
  r=run({'text':'SKU G013cad55 3개','task_id':'t'},K()); assert r['state']=='completed' and r['data']['total_price']==56700 and len(r['data']['checkouts'])==3 and len(json.loads(files['reserved_units.json']))==3
 finally:g['httpx']=oh;builtins.open=oo
