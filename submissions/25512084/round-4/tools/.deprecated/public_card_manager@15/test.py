def test(run,kit):
 import os,json,time,httpx
 class R:
  status_code=200
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 now=time.time();state={'bad':False};rows=[{'sku':'G02595b69','name':'계란','unit':'u1','grade':'C','list_price':20900,'cost':10103,'expires_at':now+30000},{'sku':'G02595b69','name':'계란','unit':'u2','grade':'C','list_price':20900,'cost':12792,'expires_at':now+90000}]
 def get(url,**kw):
  if url.endswith('/api/inventory'):return R({'item_count':3 if state['bad'] else 2,'items':rows})
  if url.endswith('/api/shops'):return R({'shops':[{'pubkey':kit.address('shop')}]})
  return R({'name':'test'})
 old=httpx.get;cwd=os.getcwd()
 try:
  httpx.get=get;os.makedirs('data/card_test/data',exist_ok=True);os.chdir('data/card_test')
  open('data/merchant_v59.py','w').write("CAP={}\nGRADE_CAP={('g02595b69','C'):11900}\n")
  json.dump({'description':'old','skills':[{'id':'keep'}]},open('card.json','w'))
  x=run({'mode':'write'},kit);assert x['written'] and '11,900크레딧 1개' in x['description']
  before=open('card.json').read();state['bad']=True;assert 'error' in run({'mode':'write'},kit) and open('card.json').read()==before
  assert len(run({'mode':'read'},kit)['board_shops'])==1
 finally:os.chdir(cwd);httpx.get=old