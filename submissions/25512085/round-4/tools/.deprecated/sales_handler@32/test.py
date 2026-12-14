def test(run,kit):
 import json,io,builtins,urllib.request,time,threading,os
 class K:
  market='http://invalid';testing=True
  def token(self,r):return 'x'
  def address(self,r):return '0xshop'
  def sign_jwt(self,p,r):return 'jwt-'+p['unit']+'-'+str(p['price'])
 store={'reserved_units.json':'{}'};units=[{'unit':'u1','cost':1000,'grade':'A'}]
 class F(io.StringIO):
  def __init__(self,n,m):super().__init__('' if 'w' in m else store.get(n,''));self.n=n;self.m=m
  def flush(self):
   if any(x in self.m for x in ('w','a','+')):store[self.n]=self.getvalue()
   return super().flush()
  def close(self):
   if not self.closed:self.flush()
   return super().close()
 oldopen=builtins.open;oldurl=urllib.request.urlopen;oldreplace=os.replace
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
  assert len([x for x in out if x.get('data')])==1
  store['reserved_units.json']='{}';a=run({'text':'계란','task_id':'same','claimed_from':'c'},K());b=run({'text':'계란','task_id':'same','claimed_from':'c'},K());assert a.get('data')==b.get('data')
  store['reserved_units.json']='{}';units[:]=[{'unit':'u1','cost':1000},{'unit':'u2','cost':1000}];a=run({'text':'계란','task_id':'a','claimed_from':'a'},K());b=run({'text':'계란','task_id':'b','claimed_from':'b'},K());assert a['data']['unit_id']!=b['data']['unit_id']
  store['reserved_units.json']='{}';units[:]=[{'unit':'vac1','cost':1}];a=run({'text':'청소기','task_id':'vac','claimed_from':'buyer'},K());b=run({'text':'청소기 98,000원 보증 미포함','task_id':'vac','claimed_from':'buyer','data':{'price':98000}},K());assert a['data']['price']==120000 and b['data']['price']==98000 and b['data']['unit_id']=='vac1'
  store['reserved_units.json']=json.dumps({'u1':{'unit':'u1','status':'pending','until':int(time.time())-1}});units[:]=[{'unit':'u1','cost':1000}];c=run({'text':'계란','task_id':'new','claimed_from':'z'},K());assert not c.get('data')
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:
  builtins.open=oldopen;urllib.request.urlopen=oldurl;os.replace=oldreplace
