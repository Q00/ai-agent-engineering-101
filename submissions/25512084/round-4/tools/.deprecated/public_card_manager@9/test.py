def test(run,kit):
 import httpx,json,os
 class R:
  status_code=200
  def __init__(self,data):self.data=data
  def raise_for_status(self):pass
  def json(self):return self.data
 old=httpx.get;cwd=os.getcwd()
 def get(url,**kw):
  if url.endswith('/api/shops'):return R({'shops':[{'pubkey':kit.address('shop'),'stock':{'x':1}}]})
  if url.endswith('/api/inventory'):return R({'sku_summary':[{'sku':'x'}]})
  return R({'name':'test'})
 try:
  httpx.get=get;os.makedirs('data/card_test',exist_ok=True);os.chdir('data/card_test')
  with open('card.json','w',encoding='utf8') as f:json.dump({'description':'새청무 쌀 5kg A 13,500, 취나물','skills':[]},f)
  x=run({'mode':'write'},kit);assert x['written'] and '새청무' not in x['card']['description']
  y=run({'mode':'read'},kit);assert y['status']==200 and len(y['board_shops'])==1
 finally:
  os.chdir(cwd);httpx.get=old
