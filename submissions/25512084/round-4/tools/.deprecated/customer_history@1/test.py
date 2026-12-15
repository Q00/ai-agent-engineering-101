def test(run,kit):
 g=run.__globals__; old=g['httpx'].Client
 class R:
  def raise_for_status(self): pass
  def json(self): return [{'seq':1,'kind':'join','data':{'pubkey':'0xabc','url':'https://old'}},{'seq':2,'kind':'settle','data':{'shop':'https://old','buyer':'buyer1','sku':'sku','amount':500}},{'seq':3,'kind':'settle','data':{'shop':'https://other'}}]
 class C:
  def __init__(self,**kw): pass
  def get(self,*a,**kw): return R()
 class K:
  market='https://market.ourolabs.ai'; shop_url='https://new'
  def address(self,role): return '0xABC'
 try:
  g['httpx'].Client=C
  x=run({'mode':'sync'},K()); assert x['count']==1
  y=run({'mode':'summary'},K()); assert y['sales'][0]['buyer_label_unverified']=='buyer1' and y['sales'][0]['sku']=='sku'
 finally: g['httpx'].Client=old
