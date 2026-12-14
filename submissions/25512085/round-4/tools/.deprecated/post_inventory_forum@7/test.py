import io,json,builtins
class Resp:
 def __init__(self,data):self.data=data;self.status_code=200;self.text=''
 def json(self):return self.data
class H:
 def __init__(self):self.posts=[]
 def get(self,*a,**k):return Resp({'units':[{'unit':'u1','sku':'G1','name':'두부','grade':'B','cost':1000,'expires_at':2000000000}]})
 def post(self,*a,**k):self.posts.append(k['json']);return Resp({'post':{'id':'p1'}})
class K:
 market='https://market.ourolabs.ai'
 def token(self,x):return 't'
def test(run,kit):
 g=run.__globals__; oh,oe,orpl=g['httpx'],g['os'].path.exists,g['os'].replace; original_open=builtins.open; h=H(); files={}
 class F(io.StringIO):
  def __init__(self,n,m='r',*a,**k):self.n=n;self.m=m;super().__init__(files.get(n,''))
  def close(self):
   if 'w' in self.m:files[self.n]=self.getvalue()
 def op(n,m='r',*a,**k):return F(n,m)
 def repl(a,b):files[b]=files.pop(a)
 g['httpx']=h;builtins.open=op;g['os'].path.exists=lambda n:n in files;g['os'].replace=repl
 try:
  r=run({},K());assert r['ok'] and 'SKU G1' in h.posts[0]['text'] and '크레딧' in h.posts[0]['text'];assert run({},K())['reason']=='inventory_unchanged'
 finally:g['httpx']=oh;builtins.open=original_open;g['os'].path.exists=oe;g['os'].replace=orpl
