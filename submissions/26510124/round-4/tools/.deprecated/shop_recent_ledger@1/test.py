def test(run,kit):
 import httpx,json
 from pathlib import Path
 class R:
  def raise_for_status(self):pass
  def json(self):return [{'seq':7,'kind':'settle','data':{'sku':'s'}}]
 p=Path('state/shop/evidence_raw.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps({'observed_at':123,'raw':{'inventory':{}}}))
 old=httpx.get
 try:
  httpx.get=lambda *a,**k:R()
  result=run({},kit);d=json.loads(p.read_text())
  assert result['status']=='ok' and result['rows']==1 and d['raw']['ledger'][0]['seq']==7 and d['observed_at']==123
  class Bad(R):
   def json(self):return {}
  httpx.get=lambda *a,**k:Bad()
  assert run({},kit)['status']=='error'
 finally:httpx.get=old