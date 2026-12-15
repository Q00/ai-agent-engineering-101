def test(run,kit):
 import json,io,builtins,urllib.request,time,threading
 class K:
  market='http://invalid';testing=True
  def token(self,r):return 'x'
  def address(self,r):return '0xshop'
  def sign_jwt(self,p,r):return 'jwt-'+p['unit']
 store={'reserved_units.json':'{}'}
 class F(io.StringIO):
  def __init__(self,n,m):super().__init__(store.get(n,''));self.n=n;self.m=m
  def close(self):
   if any(x in self.m for x in ('w','a','+')):store[self.n]=self.getvalue()
  def __exit__(self,*x):self.close()
 old_open=builtins.open;old_urlopen=urllib.request.urlopen
 def op(n,m='r',*a,**k):
  if n=='reserved_units.json':return F(n,m)
  if n=='policy.json':raise FileNotFoundError()
  return old_open(n,m,*a,**k)
 class R:
  def __enter__(self):return self
  def __exit__(self,*x):pass
  def read(self):return json.dumps([{'id':'u1','cost':1000,'grade':'A'}]).encode()
 builtins.open=op;urllib.request.urlopen=lambda *a,**k:R()
 try:
  out=[]
  ts=[threading.Thread(target=lambda i=i:out.append(run({'text':'계란','task_id':'t'+str(i),'claimed_from':'c'+str(i)},K()))) for i in (1,2)]
  [t.start() for t in ts];[t.join() for t in ts]
  assert sum(1 for x in out if x.get('data'))==1
  store['reserved_units.json']='{}'
  urllib.request.urlopen=lambda *a,**k:type('R',(object,),{'__enter__':lambda s:s,'__exit__':lambda s,*x:None,'read':lambda s:json.dumps([{'id':'u1','cost':1000},{'id':'u2','cost':1000}]).encode()})()
  a=run({'text':'계란','task_id':'a','claimed_from':'a'},K());b=run({'text':'계란','task_id':'b','claimed_from':'b'},K());again=run({'text':'계란','task_id':'a','claimed_from':'a'},K())
  assert a['data']['unit_id']!=b['data']['unit_id'] and again['data']==a['data']
  book=json.loads(store['reserved_units.json']);book[a['data']['unit_id']]['until']=int(time.time())-1;store['reserved_units.json']=json.dumps(book)
  c=run({'text':'계란','task_id':'c','claimed_from':'c'},K());assert '확인 중' in c['reply']
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:
  builtins.open=old_open;urllib.request.urlopen=old_urlopen
