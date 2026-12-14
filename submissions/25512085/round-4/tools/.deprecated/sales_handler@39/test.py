def test(run,kit):
 import json,io,builtins,urllib.request,os,threading
 class K:
  market='http://invalid';testing=True
  def token(self,r):return 'x'
  def address(self,r):return '0xshop'
  def sign_jwt(self,p,r):return 'jwt-'+p['unit']+'-'+str(p['price'])
 store={'reserved_units.json':'{}'}
 units=[{'sku':'Gab7c8b3d','unit':'u1','cost':1000,'grade':'A'},{'sku':'Gab7c8b3d','unit':'u2','cost':1100,'grade':'B'},{'sku':'Gab7c8b3d','unit':'u3','cost':1200,'grade':'C'}]
 class F(io.StringIO):
  def __init__(self,n,m):super().__init__('u' if False else ('' if 'w' in m else store.get(n,'')));self.n=n;self.m=m
  def close(self):
   if not self.closed and 'w' in self.m:store[self.n]=self.getvalue()
   super().close()
 oldopen,oldurl,oldreplace=builtins.open,urllib.request.urlopen,os.replace
 def op(n,m='r',*a,**k):
  if n in ('reserved_units.json','reserved_units.json.tmp'):return F(n,m)
  if n=='policy.json':return io.StringIO('{"target_margin_pct":10}')
  return oldopen(n,m,*a,**k)
 def url(*a,**k):return type('R',(),{'__enter__':lambda s:s,'__exit__':lambda s,*x:None,'read':lambda s:json.dumps(units).encode()})()
 def rep(a,b):store[b]=store.get(a,'')
 builtins.open=op;urllib.request.urlopen=url;os.replace=rep
 try:
  out=[]
  ts=[threading.Thread(target=lambda i=i:out.append(run({'text':'계란','task_id':'t'+str(i),'claimed_from':'c'+str(i)},K()))) for i in (1,2)]
  [t.start() for t in ts];[t.join() for t in ts]
  one_unit_two_buyers=len(out)==2 and len({x['data']['unit_id'] for x in out})==2 and all(x['data']['grade'] for x in out)
  a=run({'text':'계란','task_id':'t1','claimed_from':'c1'},K())
  retry_same_quote=a['data']==next(x['data'] for x in out if x['data']['unit_id']==a['data']['unit_id'])
  c=run({'text':'계란','task_id':'t3','claimed_from':'c3'},K())
  independent_orders=c['data']['unit_id'] not in {x['data']['unit_id'] for x in out}
  book=json.loads(store['reserved_units.json']);book[c['data']['unit_id']]['status']='pending_settlement';book[c['data']['unit_id']]['until']=1;store['reserved_units.json']=json.dumps(book)
  z=run({'text':'계란','task_id':'t4','claimed_from':'c4'},K())
  pending_after_expiry=z.get('data') is None
  assert one_unit_two_buyers and independent_orders and retry_same_quote and pending_after_expiry
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:
  builtins.open,urllib.request.urlopen,os.replace=oldopen,oldurl,oldreplace
