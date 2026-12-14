def test(run,kit):
 import httpx
 class R:
  def __init__(self,x):self.x=x
  def json(self):return self.x
  def raise_for_status(self):pass
 old=httpx.get
 def get(url,**kw):
  if url.endswith('/api/restock'):return R({'now':1000,'opens_at':1200,'closes_at':1380})
  return R({'units':[{'sku':'test-rice','unit':'r1','name':'씻어나온쌀 5kg','grade':'A','cost':10000,'list_price':18000,'expires_at':100000},{'sku':'test-egg','unit':'e1','name':'계란 20구','grade':'A','cost':5000,'list_price':8000,'expires_at':100000}]})
 httpx.get=get
 try:
  for text,name in [('쌀 있어요?','씻어나온쌀 5kg'),('쌀은 얼마예요','씻어나온쌀 5kg'),('계란 있나요','계란 20구')]:
   r=run({'text':text,'task_id':'test-'+text},kit);assert r['state']=='completed' and name in r['reply'] and r['data']['checkout_jwt']==r['data']['checkout_jwts'][0]
  r=run({'text':'좀 뭐 더 꼭'},kit);assert '지금 있는 물건' in r['reply'] and 'data' not in r
  assert run({'text':'고장 환불 요청'},kit)=={'defer':True}
 finally:httpx.get=old
