def test(run,kit):
 import os
 g=run.__globals__; old=g['httpx'].Client
 class R:
  def raise_for_status(self): pass
  def json(self): return [{'seq':1,'kind':'settle','ts':'2026-01-01','data':{'buyer_id':'b','sku':'S','grade':'C','amount':500,'product_name':'상품','shop':'x','remaining_shelf_life_seconds':9}},{'seq':2,'kind':'settle','ts':'2026-01-02','data':{'buyer_id':'b','sku':'S','grade':'B','amount':600}}]
 class C:
  def __init__(self,**kw): pass
  def get(self,*a,**kw): return R()
  def close(self): pass
 class K: market='https://market.ourolabs.ai'
 try:
  g['httpx'].Client=C; p='data/customer_history.json'
  if os.path.exists(p): os.remove(p)
  x=run({'mode':'sync'},K()); assert x['settlement_count']==2 and x['timestamp_count']==2
  y=run({'mode':'buyer','buyer':'b'},K()); assert y['profile']['sku_profiles']['S']['prices'][0]['remaining_shelf_life_seconds']==9
 finally: g['httpx'].Client=old
