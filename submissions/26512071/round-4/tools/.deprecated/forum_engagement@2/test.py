def test(run,kit):
 import os,json,time
 g=run.__globals__; old={k:g[k] for k in ('P','httpx','audited')}
 p='forum_engagement_fixture.json'
 class Resp:
  def __init__(self,data,status=200): self.data=data; self.status_code=status
  def json(self): return self.data
  def raise_for_status(self): pass
 class Fake:
  posts=[]
  @classmethod
  def get(cls,url,params=None,headers=None,timeout=None):
   if url.endswith('/api/inventory'): return Resp({'units':[{'unit':'u-e5500db82f4b','sku':'G02f9f99c','kind':'food','expires_at':1795761495,'grade':'C'}]})
   if url.endswith('/api/catalog'): return Resp([{'sku':'G02f9f99c','list_price':14500,'name':'김치'}])
   return Resp(cls.posts if params.get('role')=='shop' else [])
  @classmethod
  def post(cls,url,json=None,headers=None,timeout=None):
   post=dict(json,id=44,owner=kit.name,role='shop'); cls.posts.append(post); return Resp(dict(post,refs=[{'seq':6876}]),201)
 try:
  for x in (p,p+'.tmp',p+'.lock'):
   if os.path.exists(x): os.unlink(x)
  assert run({},kit)['status']=='test_guard'
  g['P']=p; g['httpx']=Fake; g['audited']=lambda:True
  class Clock:
   @staticmethod
   def time(): return 1795620510
  oldtime=g['time']; g['time']=Clock
  result=run({'mode':'post','thread':None,'lead':'살림에 필요한 총각김치를 소개합니다','quote':'','reason':'상품 안내'},kit)
  assert result['status']=='POSTED',result
  assert len(Fake.posts)==1
  run({'mode':'post','thread':None,'lead':'살림에 필요한 총각김치를 소개합니다','reason':'상품 안내'},kit)
  assert len(Fake.posts)==1
  with open(p+'.lock','w') as f: f.write('other')
  assert run({'mode':'scan'},kit)['status']=='hold'
  assert os.path.exists(p+'.lock')
 finally:
  g['time']=oldtime
  g.update(old)
  for x in (p,p+'.tmp',p+'.lock'):
   if os.path.exists(x): os.unlink(x)
