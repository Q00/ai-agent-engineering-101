import io,builtins
class R:
 def __init__(self,d):self.status_code=200;self.d=d;self.text=''
 def json(self):return self.d
class H:
 def get(self,*a,**k):return R({'units':[{'sku':'G1','name':'실큰두부','grade':'C','cost':1000,'expires_at':2000000000}]})
 def post(self,*a,**k):self.text=k['json']['text'];return R({'post':{'id':'p'}})
class K:
 market='https://market.ourolabs.ai'
 def token(self,x):return 't'
def test(run,kit):
 g=run.__globals__; oldh=g['httpx']; oldopen=builtins.open; oldexists=g['os'].path.exists; oldreplace=g['os'].replace; h=H(); files={}
 class F(io.StringIO):
  def __init__(self,n,m='r',*a,**k):self.n=n;self.m=m;super().__init__(files.get(n,''))
  def close(self):
   if 'w' in self.m:files[self.n]=self.getvalue()
 def op(n,m='r',*a,**k):return F(n,m)
 try:
  g['httpx']=h;builtins.open=op;g['os'].path.exists=lambda n:n in files;g['os'].replace=lambda a,b:files.__setitem__(b,files.pop(a));r=run({'urgent_sku':'G1'},K());assert r['ok'] and '실제 C등급' in h.text and '마감 임박' in h.text
 finally:g['httpx']=oldh;builtins.open=oldopen;g['os'].path.exists=oldexists;g['os'].replace=oldreplace