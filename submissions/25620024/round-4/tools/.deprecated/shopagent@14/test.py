import json,time
class Resp:
 def json(self): return {'units':[{'unit':'u1','sku':'oat','name':'귀리','category':'곡물','list_price':1000,'cost':500,'grade':'A','expires_at':time.time()+86400,'cert':'c'}]}
def test(run,kit):
 old=__import__('httpx').get
 __import__('httpx').get=lambda *a,**k:Resp()
 r=run({'text':'귀리'},kit)
 __import__('httpx').get=old
 assert r.get('state')=='completed' and r['data'].get('checkout_jwt')
 assert r['data']['price']>=__import__('math').ceil((500*1.05+210)/.99)
 assert '남은 유통기한 약' in r['reply']
 assert run({'text':'환불해 주세요'},kit).get('defer') is True