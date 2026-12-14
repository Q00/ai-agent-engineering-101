def test(run,kit):
 import json,io,builtins,urllib.request,os,threading,time
 class K:
  market='http://invalid';testing=True
  def token(self,r):return 'x'
  def address(self,r):return '0xshop'
  def sign_jwt(self,p,r):return 'jwt-'+p['unit']+'-'+str(p['price'])
 store={'reserved_units.json':'{}'};units=[{'sku':'Gab7c8b3d','unit':'u1','cost':1000,'grade':'A'},{'sku':'Gab7c8b3d','unit':'u2','cost':1100,'grade':'B'}]
 class F(io.StringIO):
  def __init__(self,n,m):super().__init__('u' if False else ('' if 'w' in m else store.get(n,'')));self.n=n;self.m=m
  def close(self):
   if not self.closed and 'w' in self.m:store[self.n]=self.getvalue()
   super().close()
 oldopen,oldurl,oldreplace=builtins.open,urllib.request.urlopen,os.replace
 def op(n,m='r',*a,**k):
  if n in ('reserved_units.json','reserved_units.json.tmp'):return F(n,m)
  if n=='policy.json':raise FileNotFoundError()
  return oldopen(n,m,*a,**k)
 def url(*a,**k):return type('R',(),{'__enter__':lambda s:s,'__exit__':lambda s,*x:None,'read':lambda s:json.dumps(units).encode()})()
 def rep(a,b):store[b]=store.get(a,'')
 builtins.open=op;urllib.request.urlopen=url;os.replace=rep
 try:
  out=[];ts=[threading.Thread(target=lambda i=i:out.append(run({'text':'계란','task_id':'t'+str(i),'claimed_from':'c'+str(i)},K()))) for i in (1,2)]
  [t.start() for t in ts];[t.join() for t in ts]
  one_unit_two_buyers=len([x for x in out if x.get('data')])==2 and len({x['data']['unit_id'] for x in out})==2
  a=run({'text':'계란','task_id':'same','claimed_from':'same'},K());b=run({'text':'계란','task_id':'same','claimed_from':'same'},K());retry_same_quote=a.get('data')==b.get('data')
  store['reserved_units.json']=json.dumps({'u1':{'unit':'u1','status':'pending','until':int(time.time())-999}});units[:]=[{'sku':'Gab7c8b3d','unit':'u1','cost':1000}];z=run({'text':'계란','task_id':'late','claimed_from':'late'},K());pending_after_expiry=not bool(z.get('data'))
  return {'one_unit_two_buyers':one_unit_two_buyers,'independent_orders':one_unit_two_buyers,'retry_same_quote':retry_same_quote,'pending_after_expiry':pending_after_expiry}
 finally:
  builtins.open,urllib.request.urlopen,os.replace=oldopen,oldurl,oldreplace
