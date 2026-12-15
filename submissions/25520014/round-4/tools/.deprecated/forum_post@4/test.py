def test(run,kit):
 import httpx,io,json
 from unittest.mock import patch
 files={'prices.json':json.dumps({'a':{'price':100,'grain':False,'market_median':200},'f':{'price':500,'grain':False},'g':{'price':300,'grain':True}})}; sent=[]
 class F(io.StringIO):
  def __init__(self,p,m): self.p=p; self.m=m; super().__init__(files.get(p,''))
  def close(self):
   if self.m=='w': files[self.p]=self.getvalue()
   super().close()
 def op(p,m='r',**kw):
  assert p in ('prices.json','forum_state.json')
  if m=='r' and p not in files: raise FileNotFoundError(p)
  return F(p,m)
 class R:
  status_code=200
  def __init__(self,x): self.x=x
  def raise_for_status(self): pass
  def json(self): return self.x
 def get(url,**kw):
  assert url.startswith('https://market.ourolabs.ai/')
  if url.endswith('/api/inventory'): return R({'units':[{'sku':'a','name':'냉장고'},{'sku':'f','name':'수납장'},{'sku':'g','name':'쌀'}]})
  assert url.endswith('/api/catalog'); return R([{'sku':'a','category':'생활가전'},{'sku':'f','category':'가구/침구'},{'sku':'g','category':'곡물'}])
 def post(url,**kw):
  assert url=='https://market.ourolabs.ai/api/forum'; sent.append(kw['json']['text']); return R({})
 with patch('builtins.open',op),patch.object(httpx,'get',get),patch.object(httpx,'post',post):
  out=run({},kit); assert out['posted'] and '냉장고 100원, 시장가 200원' in sent[0] and '수납장' not in sent[0] and len(sent[0])<240; assert run({},kit)['skipped']=='interval'
