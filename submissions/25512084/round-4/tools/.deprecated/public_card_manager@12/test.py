def test(run,kit):
 import os,json,time,httpx
 class R:
  def __init__(self,x):self.x=x;self.status_code=200
  def raise_for_status(self):pass
  def json(self):return self.x
 now=time.time();state={'bad':False}
 rows=[{'sku':'G02f9f99c','name':'김치','unit':'u1','grade':'C','list_price':14500,'cost':9000,'expires_at':now+600},{'sku':'G02f9f99c','name':'김치','unit':'u2','grade':'C','list_price':14500,'cost':9000,'expires_at':now+90000},{'sku':'G02f9f99c','name':'김치','unit':'u3','grade':'C','list_price':14500,'expires_at':now-1}]
 def get(url,**kw):
  if url.endswith('/api/inventory'):return R({'item_count':4 if state['bad'] else 3,'items':rows})
  if url.endswith('/api/shops'):return R({'shops':[{'pubkey':kit.address('shop')}]})
  return R({'name':'test'})
 old=httpx.get;cwd=os.getcwd()
 try:
  httpx.get=get;os.makedirs('data/card_test/data',exist_ok=True);os.chdir('data/card_test')
  open('data/merchant_v59.py','w').write("CAP={'g02f9f99c':4700}\nGRADE_CAP={}\n")
  json.dump({'description':'old','skills':[{'id':'keep'}],'custom':3},open('card.json','w'))
  x=run({'mode':'write'},kit);assert x['written'] and '4,700크레딧 2개' in x['description'] and '기한 임박' in x['description'] and 'KST' not in x['description']
  c=json.load(open('card.json'));assert c['custom']==3 and c['skills'][0]['id']=='keep'
  before=open('card.json').read();state['bad']=True;assert 'error' in run({'mode':'write'},kit) and open('card.json').read()==before
  assert len(run({'mode':'read'},kit)['board_shops'])==1
 finally:os.chdir(cwd);httpx.get=old
