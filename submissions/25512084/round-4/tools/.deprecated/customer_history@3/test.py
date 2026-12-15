def test(run,kit):
 import os
 g=run.__globals__;oldc=g['httpx'].Client
 class R:
  def raise_for_status(self):pass
  def json(self):return [{'seq':1,'kind':'settle','timestamp':'2026-01-01','data':{'buyer_id':'b','order':'legacy','sku':'S','grade':'C','amount':500}},{'seq':2,'kind':'settle','timestamp':'2026-01-02','data':{'buyer_id':'b','sku':'S','grade':'B','amount':600}}]
 class C:
  def __init__(self,**kw):pass
  def get(self,*a,**kw):return R()
 class K:market='https://market.ourolabs.ai'
 try:
  g['httpx'].Client=C
  p='data/customer_history.json'
  if os.path.exists(p): os.remove(p)
  x=run({'mode':'sync'},K());assert x['settlement_count']==2 and x['buyer_count']==1 and x['repeat_buyer_count']==1
 finally:g['httpx'].Client=oldc
