import time
class Resp:
 def json(self):return {'units':[{'unit':'u1','sku':'oat','name':'특 귀리','category':'곡물','list_price':1000,'cost':500,'grade':'A','expires_at':time.time()+86400,'cert':'c'}]}
def test(run,kit):
 import httpx
 old=httpx.get;httpx.get=lambda *a,**k:Resp()
 try:
  r=run({'text':'귀리'},kit)
  assert r.get('state')=='completed' and r['data'].get('checkout_jwt')
  assert r['data']['price']>=__import__('math').ceil((500*1.05+210)/.99)
  assert '시장 인증 등급은 A' in r['reply']
  assert run({'text':'환불해 주세요'},kit).get('defer') is True
 finally:httpx.get=old