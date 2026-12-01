def test(run,kit):
 g=run.__globals__; http=g['httpx']; old=http.get
 class R:
  status_code=200; is_success=True
  def __init__(self,body): self.body=body
  def json(self): return self.body
 class K:
  market='https://market.ourolabs.ai'; name='shop'; shop_url='https://shop.example/'
  def token(self,role): return 'test'
 try:
  http.get=lambda *a,**kw:R({'units':[{'sku':'a','grade':'A','expires_at':123} for _ in range(7)]})
  item=run({'paths':['/api/inventory'],'compact':True},K())['results'][0]
  assert item['status']==200 and item['body']['total']==7 and item['body']['skus'][0]['quantity']==7 and item['body']['skus'][0]['grades']=={'A':7} and isinstance(item['observed_at'],int)
  assert len(run({'paths':['/api/inventory']},K())['results'][0]['body']['units'])==7
  rows=[{'seq':8,'kind':'sale','round':4,'ts':1,'data':{'shop':'shop/'}},{'seq':12,'kind':'sale','round':4,'ts':2,'data':{'shop':'https://shop.example'}},{'seq':10,'kind':'other','round':3,'ts':3,'data':{'shop':'shop'}},{'seq':11,'kind':'sale','round':4,'ts':4,'data':{'shop':'else'}}]
  http.get=lambda *a,**kw:R(rows)
  b=run({'paths':['/api/ledger/'],'compact':True},K())['results'][0]['body']
  assert b['last_seq']==11 and b['max_seq']==12 and b['latest_cursor']==12 and b['round4_count']==3 and b['by_kind']=={'sale':2,'other':1} and b['scope']=='returned_page_only' and b['page_count']==4
  assert run({'paths':['/api/ledger']},K())['results'][0]['body']==rows
 finally: http.get=old
