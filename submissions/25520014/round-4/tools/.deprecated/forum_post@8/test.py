def test(run,kit):
 import httpx,io,json
 from unittest.mock import patch
 prices={str(i):{'price':1000,'grain':i>=3,'market_median':2000,'units':[{'cost':1,'price':5000,'grade':'A'}]} for i in range(8)}
 files={'prices.json':json.dumps(prices),'forum_state.json':json.dumps({'when':0,'count':4})}; sent=[]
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
  if url.endswith('/api/inventory'): return R({'units':[{'sku':str(i),'cost':99999,'grade':'A','name':('[삼성무료설치] 가전제품이름 RF29A5000 ' if i<3 else '국산 곡물제품이름')+str(i)+(' 1봉 2' if i>=3 else '')} for i in range(8)]})
  assert url.endswith('/api/catalog'); return R([{'sku':str(i),'category':'가전' if i<3 else '곡물'} for i in range(8)])
 def post(url,**kw):
  assert url=='https://market.ourolabs.ai/api/forum'; sent.append(kw['json']['text']); return R({})
 with patch('builtins.open',op),patch.object(httpx,'get',get),patch.object(httpx,'post',post):
  out=run({},kit); t=sent[0]; assert out['posted'] and len(t)<240 and t.count('시장가 2,000원')==3 and '5,000' not in t and '1,000원, 시장가' in t and '[' not in t and 'RF29A5000' not in t and '1봉' not in t and '국산' not in t and 'A등급' in t and sum(('곡물제품이름'+str(i)) in t for i in range(3,8))>=3; assert run({},kit)['skipped']=='interval'
