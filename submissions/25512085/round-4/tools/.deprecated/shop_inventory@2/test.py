def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].get
 class R:
  def raise_for_status(self):pass
  def json(self):return {'balance':99,'units':[{'sku':'G1','name':'아주 긴 상품 이름 테스트','grade':'B','cost':30,'expires_at':time.time()+7200},{'sku':'G1','name':'아주 긴 상품 이름 테스트','grade':'C','cost':20,'expires_at':time.time()+3600},{'sku':'G2','name':'차','grade':'A','cost':5,'expires_at':time.time()+10800}]}
 g['httpx'].get=lambda *a,**k:R()
 try:
  x=run({},kit);assert x['ok'] and x['balance']==99 and x['total_skus']==2 and x['total_units']==3
  a=[v for v in x['items'] if v['sku']=='G1'][0];assert a['ABC']=='0/1/1' and a['min_price']==20 and 0<=a['min_h']<=1
 finally:g['httpx'].get=old
