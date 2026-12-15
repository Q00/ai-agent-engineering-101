def test(run,kit):
 import json,io,builtins,urllib.request,time,threading,os
 class K:
  market='http://invalid';testing=True
  def token(self,r):return 'x'
  def address(self,r):return '0xshop'
  def sign_jwt(self,p,r):return 'jwt-'+p['unit']
 store={'reserved_units.json':'{}'}
 class F(io.StringIO):
  def __init__(self,n,m):super().__init__(store.get(n,''));self.n=n;self.m=m
  def close(self):
   if not self.closed and any(x in self.m for x in ('w','a','+')):store[self.n]=self.getvalue()
   super().close()
 oldopen=builtins.open;oldurl=urllib.request.urlopen;oldreplace=os.replace
 def op(n,m='r',*a,**k):
  if n in ('reserved_units.json','reserved_units.json.tmp'):return F(n,m)
  if n=='policy.json':raise FileNotFoundError()
  return oldopen(n,m,*a,**k)
 def url(*a,**k):return type('R',(),{'__enter__':lambda s:s,'__exit__':lambda s,*x:None,'read':lambda s:json.dumps([{'id':'u1','cost':1000,'grade':'A'},{'id':'u2','cost':1000,'grade':'B'}]).encode()})()
 def rep(a,b):store[b]=store.get(a,'')
 builtins.open=op;urllib.request.urlopen=url;os.replace=rep
 try:
  out=[];ts=[threading.Thread(target=lambda i=i:out.append(run({'text':'계란','task_id':'t'+str(i),'claimed_from':'c'+str(i)},K()))) for i in (1,2)]
  [t.start() for t in ts];[t.join() for t in ts]
  assert len(out)==2 and len({x['data']['unit_id'] for x in out})==2
  store['reserved_units.json']='{}';a=run({'text':'계란','task_id':'same','claimed_from':'c'},K());b=run({'text':'계란','task_id':'same','claimed_from':'c'},K());assert a.get('data')==b.get('data')
  store['reserved_units.json']=json.dumps({'u1':{'unit':'u1','status':'pending','until':int(time.time())-1}});c=run({'text':'계란','task_id':'new','claimed_from':'z'},K());assert c.get('data',{}).get('unit_id')=='u2'
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:
  builtins.open=oldopen;urllib.request.urlopen=oldurl;os.replace=oldreplace
