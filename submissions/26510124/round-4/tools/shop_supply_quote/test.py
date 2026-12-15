def test(run,kit):
 import httpx,json
 from pathlib import Path
 class R:
  status_code=402
  def json(self):return {'quote':'q','total':100,'goods':100,'storage':0,'units':[{'sku':'s'}],'pay':{'to':'0x1','wei':'100','data':'0x'}}
 old=httpx.post;calls=[]
 def post(*a,**kw):calls.append(kw);return R()
 try:
  httpx.post=post
  x=run({'sku':'s'},kit);assert x['status']=='quoted' and x['response']['quote']=='q' and calls[0]['json']=={'sku':'s','qty':1} and calls[0]['headers']['Authorization'].startswith('Bearer ')
  assert run({'sku':'s'},kit)['reason']=='existing_quote' and len(calls)==1
  assert json.loads(Path('state/shop/supply_quote.json').read_text())['response']['total']==100
 finally:httpx.post=old