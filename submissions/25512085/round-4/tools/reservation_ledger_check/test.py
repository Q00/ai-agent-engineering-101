def test(run,kit):
 g=run.__globals__
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 old=g['httpx'].get
 calls=[]
 def get(*a,**k):
  calls.append(a[0]);return R({'units':[{'sku':'GTEST0001','id':'u-live'}]} if 'inventory' in a[0] else [])
 g['httpx'].get=get
 try:
  out=run({'sku':'GTEST0001'},kit);assert out['ok'] and out['inventory_units']==1
 finally:g['httpx'].get=old
 return {'ok':True}
