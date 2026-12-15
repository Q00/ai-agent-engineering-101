def test(run,kit):
 class K:
  market='https://market.ourolabs.ai'
  def token(self,role):
   assert role=='shop'; return 's'
 class R:
  def __init__(self,d): self.d=d
  def raise_for_status(self): pass
  def json(self): return self.d
 class H:
  def get(self,url,**kw):
   assert kw['headers']['authorization']=='Bearer s'
   if url.endswith('/api/forum'):
    assert kw['params']=={'since':8,'limit':100}
    return R([{'id':9,'text':'문의'}, {'id':10,'thread':9,'text':'답변'}])
   return R([{'sku':'s','name':'계란','kind':'food','list_price':10}])
 g=run.__globals__; old=g['httpx']; g['httpx']=H()
 try:
  p=run({'mode':'post','post_id':9},K()); assert p['post']['id']==9 and len(p['replies_in_page'])==1 and not p['replies_complete']
  c=run({'mode':'catalog','query':['계란']},K()); assert c['items'][0]['sku']=='s'
  assert run({'mode':'post','post_id':'9'},K())['error']=='invalid_post_id'
 finally: g['httpx']=old
