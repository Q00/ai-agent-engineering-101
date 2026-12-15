def test(run,kit):
 g=run.__globals__
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'sku':'Gab7c8b3d'},{'sku':'Gab7c8b3d'},{'sku':'G159be1f8'}]}
 oldget=g['httpx'].get; g['httpx'].get=lambda *a,**k:R()
 try:
  out=run({'sku':'Gab7c8b3d'},kit)
  assert out['stock']['Gab7c8b3d']==2 and out['available']['Gab7c8b3d']>=0
 finally: g['httpx'].get=oldget
 return {'ok':True}
