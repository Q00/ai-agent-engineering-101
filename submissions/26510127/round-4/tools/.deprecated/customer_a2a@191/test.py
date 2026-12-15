def test(run,kit):
 class R:
  def json(self): return {'items':[{'sku':'S1','name':'포근 이불','category':'침구/이불','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'}]}
 kit.httpx_get=lambda *a,**k:R()
 o=run({'text':'이불 보여줘','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
 assert '포근 이불' in o['reply']
 assert '600' in o['reply']
 assert '전액 환불' in o['reply']
