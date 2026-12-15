def test(run,kit):
 import httpx,io,json,time
 from unittest.mock import patch
 prices={'a':{'price':1000,'grain':False,'market_median':2000},'g':{'price':9000,'grain':True,'by_grade':{'A':{'price':15500},'B':{'price':11600},'C':{'price':9300}}}}
 files={'prices.json':json.dumps(prices),'forum_state.json':json.dumps({'when':0,'count':1})}; sent=[]
 class F(io.StringIO):
  def __init__(self,p,m): self.p=p; self.m=m; super().__init__(files.get(p,''))
  def close(self):
   if self.m=='w': files[self.p]=self.getvalue()
   super().close()
 def op(p,m='r',**kw):
  assert p in ('prices.json','forum_state.json')
  return F(p,m)
 class R:
  status_code=200
  def __init__(self,x): self.x=x
  def raise_for_status(self): pass
  def json(self): return self.x
 def get(url,**kw):
  if url.endswith('/api/inventory'):
   now=time.time(); us=[{'sku':'a','name':'[삼성무료설치] 건조기 DV90T5000 9kg','grade':'A'}]
   us+=[{'sku':'g','name':'독도사랑 새청무 쌀 5kg','grade':x,'supplied_at':now-60} for x in 'CBA']
   return R({'units':us})
  return R([{'sku':'a','category':'가전'},{'sku':'g','category':'식품>곡물'}])
 def post(url,**kw):
  sent.append(kw['json']['text']); return R({})
 with patch('builtins.open',op),patch.object(httpx,'get',get),patch.object(httpx,'post',post):
  out=run({},kit); t=sent[0]
  assert out['posted'] and len(t)<240 and t.split('\n')[0]=='시장가보다 싸게 쌀다팜'
  assert '오늘 들어온 쌀' in t and 'A등급 15,500원' in t and 'B등급 11,600원' in t and 'C등급 9,300원' in t
  assert t.count('A등급 15,500원')==1
  assert '시장가 2,000원' in t and '[' not in t and 'DV90T5000' not in t
  assert run({},kit)['skipped']=='interval'
