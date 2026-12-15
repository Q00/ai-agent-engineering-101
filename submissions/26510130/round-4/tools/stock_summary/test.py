def test(run,kit):
 import logic
 class R:
  def raise_for_status(self): pass
  def json(self): return {'balance':500000,'units':[{'sku':'fridge','cost':400000,'grade':'A'},{'sku':'rice','cost':10000,'grade':'A'}]}
 old=logic.httpx.get; logic.httpx.get=lambda *a,**k:R()
 try:
  o=run({'sku':'rice'},kit); assert o['fresh_cost']==10000 and o['big_cost']==400000 and list(o['items'])==['rice']
 finally: logic.httpx.get=old
