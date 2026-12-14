def test(run,kit):
 import json,io,builtins,urllib.request,time
 class K:
  market='http://invalid'; testing=True
  def token(self,r):return 'x'
  def address(self,r):return '0xshop'
  def sign_jwt(self,p,r):return 'jwt-'+p['unit']
 store={'reserved_units.json':'{}'}
 class F(io.StringIO):
  def __init__(self,name,mode):super().__init__(store.get(name,''));self.name=name;self.mode=mode
  def close(self):
   if any(x in self.mode for x in ('w','a','+')):store[self.name]=self.getvalue()
  def __exit__(self,*x):self.close()
 old_open=builtins.open; old_urlopen=urllib.request.urlopen
 def op(name,mode='r',*a,**kw):
  if name=='reserved_units.json':return F(name,mode)
  if name=='policy.json':raise FileNotFoundError()
  return old_open(name,mode,*a,**kw)
 class R:
  def __enter__(self):return self
  def __exit__(self,*x):pass
  def read(self):return json.dumps([{'id':'u1','cost':1000,'grade':'A'},{'id':'u2','cost':1000,'grade':'B'}]).encode()
 builtins.open=op;urllib.request.urlopen=lambda *a,**k:R()
 try:
  a=run({'text':'계란','task_id':'t1','claimed_from':'a'},K());b=run({'text':'계란','task_id':'t2','claimed_from':'b'},K());again=run({'text':'계란','task_id':'t1','claimed_from':'a'},K())
  book=json.loads(store['reserved_units.json']);assert a['data']['unit_id']!=b['data']['unit_id'];assert again['data']==a['data']
  book[a['data']['unit_id']]['until']=int(time.time())-1;store['reserved_units.json']=json.dumps(book)
  c=run({'text':'계란','task_id':'t3','claimed_from':'c'},K());assert c['state']=='input_required' and '확인 중' in c['reply']
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:
  builtins.open=old_open;urllib.request.urlopen=old_urlopen
