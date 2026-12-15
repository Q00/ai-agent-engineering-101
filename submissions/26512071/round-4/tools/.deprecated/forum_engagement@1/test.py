import os,time

def test(run,kit):
 g=run.__globals__; oldp=g['P']; oldh=g['httpx']; olda=g['audited']; p='forum_engagement_fixture.json'
 for x in (p,p+'.tmp',p+'.lock'):
  try: os.unlink(x)
  except FileNotFoundError: pass
 class R:
  def __init__(self,obj,status=200): self.obj=obj; self.status_code=status
  def json(self): return self.obj
  def raise_for_status(self):
   if self.status_code>=400: raise ValueError('http')
 class Fake:
  def __init__(self): self.posts=[]
  def get(self,url,params=None,headers=None,timeout=None):
   if url.endswith('/api/inventory'): return R({'units':[{'unit':'u-e5500db82f4b','sku':'G02f9f99c','kind':'food','expires_at':1795761495,'grade':'C'}]})
   if url.endswith('/api/catalog'): return R([{'sku':'G02f9f99c','name':'테스트 상품','list_price':1234}])
   if params.get('role')=='buyer': return R([])
   return R(self.posts)
  def post(self,url,json=None,headers=None,timeout=None):
   row={'id':900,'owner':kit.name,'role':'shop','text':json['text'],'thread':json['thread'],'refs':[{'seq':6876}]}; self.posts.append(row); return R({'post':row},201)
 class K:
  testing=True; market=kit.market; name=kit.name; shop_url=kit.shop_url
  def token(self,role): return 'fake'
 fake=Fake()
 try:
  g['P']=p; g['httpx']=fake; g['audited']=lambda:True
  # Fixture clock is before the mandated unit expiry.
  original=g['time'].time; g['time'].time=lambda:1795617634
  result=run({'mode':'post','thread':None,'lead':'살림에 필요한 총각김치를 확인해 주세요','quote':'','reason':'fixture'},K())
  assert result['status']=='POSTED',result
  again=run({'mode':'post','thread':None,'lead':'살림에 필요한 총각김치를 확인해 주세요','quote':'','reason':'fixture'},K())
  assert len(fake.posts)==1 and again['status']=='hold',(again,len(fake.posts))
 finally:
  g['time'].time=original; g['P']=oldp; g['httpx']=oldh; g['audited']=olda
  for x in (p,p+'.tmp',p+'.lock'):
   try: os.unlink(x)
   except FileNotFoundError: pass
