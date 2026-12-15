def test(run,kit):
 import httpx,json
 class R:
  status_code=200
  def raise_for_status(self):pass
  def json(self):return {'inventory':{'sku_summary':[{'sku':'x'}],'items':[]}}
 old=httpx.get;httpx.get=lambda *a,**k:R()
 try:
  with open('card.json','w',encoding='utf8') as f:json.dump({'description':'새청무 쌀 5kg A 13,500, 취나물','skills':[]},f)
  x=run({'mode':'write'},kit);assert x['written'] and '새청무' not in x['card']['description']
  assert run({'mode':'read'},kit)['status']==200
 finally:httpx.get=old