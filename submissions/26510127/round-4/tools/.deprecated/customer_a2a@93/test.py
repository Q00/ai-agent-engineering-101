def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return {'inventory':[{'sku':'SKU1','name':'초록 소파','category':'가구/소파','list_price':1000,'unit_id':'U1','grade':'A','cert':'C1'}]}
 old=httpx.get; calls=[]; httpx.get=lambda *a,**k:(calls.append(1) or R())
 try:
  o=run({'text':'소파 사고 싶어요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
  assert len(calls)==1 and o['state']=='completed' and 'checkout_jwt' in o['data'] and '600' in o['reply']
 finally: httpx.get=old