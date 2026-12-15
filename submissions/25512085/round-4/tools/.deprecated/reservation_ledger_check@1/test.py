def test(run,kit):
 g=run.__globals__
 class R:
  def raise_for_status(self): pass
  def json(self): return {'ledger':[{'seq':1,'data':{'sku':'GTEST0001','order':'o','unit':'u','tx_hash':'0x1'}}]}
 oldget=g['httpx'].get; g['httpx'].get=lambda *a,**k:R()
 try:
  out=run({'sku':'GTEST0001'},kit)
  assert out['ok'] and out['ledger_hits'][0]['settled'] is True
 finally: g['httpx'].get=oldget
 return {'ok':True}
