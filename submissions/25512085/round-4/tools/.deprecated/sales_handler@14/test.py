import io,json,time,builtins
class Resp:
 def raise_for_status(self):pass
 def json(self):return {'units':[{'unit':'soy','sku':'Gsoy','name':'두유 24개','category':'식품>계란/유제품','grade':'C','cost':3000,'expires_at':time.time()+9000},{'unit':'egg','sku':'Gegg','name':'무항생제 유정란 20구','category':'식품>계란','grade':'C','cost':5637,'expires_at':time.time()+9000}]}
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
  r=run({'text':'계란 20구 하나 주문','task_id':'t'},K()); assert r['state']=='completed' and r['data']['unit']=='egg' and r['data']['price']>5637
 finally:g['httpx']=oh;builtins.open=oo
