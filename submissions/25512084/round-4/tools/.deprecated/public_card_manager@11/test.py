def test(run,kit):
 import httpx,json,os
 class R:
  status_code=200
  def __init__(self,d):self.d=d
  def raise_for_status(self):pass
  def json(self):return self.d
 old=httpx.get;cwd=os.getcwd(); state={'bad':False}
 def get(url,**kw):
  if url.endswith('/api/inventory'):return R({'body':{'item_count':3 if state['bad'] else 2,'items':[{'sku':'a','name':'생수'},{'sku':'a','name':'생수'}]}})
  if url.endswith('/api/shops'):return R({'shops':[{'pubkey':kit.address('shop')}]})
  return R({'name':'test'})
 try:
  httpx.get=get;os.makedirs('data/card_test',exist_ok=True);os.chdir('data/card_test')
  with open('card.json','w',encoding='utf8') as f:json.dump({'description':'old','skills':[{'id':'keep'}],'custom':3},f)
  x=run({'mode':'write'},kit);assert x['written'] and x['sku_count']==1 and '생수' in x['card']['description'] and x['card']['custom']==3 and x['card']['skills'][0]['id']=='keep'
  before=open('card.json',encoding='utf8').read();state['bad']=True;assert 'error' in run({'mode':'write'},kit);assert open('card.json',encoding='utf8').read()==before
  assert len(run({'mode':'read'},kit)['board_shops'])==1
 finally:os.chdir(cwd);httpx.get=old
