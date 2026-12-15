def test(run,kit):
 import io,json,time,httpx
 from unittest.mock import patch
 files={'prices.json':json.dumps({'g':{'grain':True,'price':1000},'o':{'grain':True,'price':1100},'a':{'grain':False,'price':2000,'market_median':3000}}),'forum_state.json':json.dumps({'when':0,'count':0})}
 def op(p,m='r',**kw):
  assert p in files and m=='r'; return io.StringIO(files[p])
 class R:
  status_code=200
  def __init__(self,x): self.x=x
  def raise_for_status(self): pass
  def json(self): return self.x
 def get(url,**kw):
  assert url.startswith(kit.market)
  if url.endswith('/api/inventory'): return R({'units':[{'sku':'g','name':'새청무 쌀 5kg','grade':'B','supplied_at':time.time()-100},{'sku':'o','name':'귀리','grade':'A','supplied_at':time.time()-10},{'sku':'a','name':'냉장고','grade':'A'}]})
  assert url.endswith('/api/catalog'); return R([{'sku':'a','category':'가전'}])
 with patch('builtins.open',op),patch.object(httpx,'get',get):
  t=run({'dry_run':True},kit)['text']; assert len(t)<240 and '오늘 들어온 쌀: 새청무' in t and '귀리 A등급' in t and t.startswith('냉장고 2,000원 원가 판매 (쌀다팜)')
