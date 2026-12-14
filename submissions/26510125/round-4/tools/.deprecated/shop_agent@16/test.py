def test(run,kit):
 class R:
  def json(self): return {'units':[{'sku':'G12345678','name':'새청무 쌀 5kg','price':13000,'grade':'A','quantity':2,'unit':'u1'},{'sku':'G87654321','name':'우유 1L','price':2000,'grade':'B','quantity':1,'unit':'u2'}],'restock':{'opens_at':123}}
 import httpx
 old=httpx.get; httpx.get=lambda *a,**kw:R()
 try:
  assert '없습니다' in run({'text':'치약'},kit)['reply']
  assert len(run({'text':'쌀 5kg 우유'},kit)['data']['checkout_jwts'])==2
  assert len(run({'text':'G12345678'},kit)['data']['checkout_jwts'])==1
  assert '쌀' in run({'text':'안녕하세요'},kit)['reply']
 finally: httpx.get=old