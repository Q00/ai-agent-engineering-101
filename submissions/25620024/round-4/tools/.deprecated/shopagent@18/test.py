import time,math
class Resp:
 def json(self):return {'units':[{'unit':'u1','sku':'oat','name':'특 귀리','category':'곡물','list_price':1000,'cost':500,'grade':'A','expires_at':time.time()+86400,'cert':'c'}]}
def test(run,kit):
 import httpx
 old=httpx.get;httpx.get=lambda *a,**k:Resp()
 try:
  r=run({'text':'귀리'},kit)
  assert r.get('state')=='completed' and r['data'].get('checkout_jwt')
  assert r['data']['price']>=math.ceil((500*1.05+210)/.99)
  assert r['data']['price']<=1000
  assert '시장 인증 등급은 A' in r['reply']
  assert '남은 유통기한' in r['reply']
  assert run({'text':'환불해 주세요'},kit).get('defer') is True
  g=run.__globals__
  assert '② 다른 가게의 최근 거래가' in g['DESC'] and '집밥 재료 전문' in g['DESC']
  assert '⑥ 오픈 기념 특가 찬스' in g['DESC']
  assert g['promo_price'](10000,3000,0)==9000
  assert g['promo_price'](10000,9500,0)==9500
  assert g['promo_price'](10000,3000,3)==10000
  assert g['promo_price'](10000,3000,9)==9000
  now=int(time.time()); rr={'A':.85,'B':.73,'C':.58}
  fresh={'updated_at':now-60,'skus':{'s':{'A':{'min':8000,'median':9000,'n':3}}}}
  assert g['dyn_ref'](fresh,'s','A',rr,now)==8000.0
  assert abs(g['dyn_ref'](fresh,'s','B',rr,now)-8000/.85*.73)<1e-6
  assert g['dyn_ref'](fresh,'zz','A',rr,now) is None
  stale={'updated_at':now-7200,'skus':fresh['skus']}
  assert g['dyn_ref'](stale,'s','A',rr,now) is None
  assert g['dyn_price'](10000,3000,8500,8000.0)==(7920,False)
  assert g['dyn_price'](10000,8000,8500,8000.0)==(8000,True)
  assert g['dyn_price'](10000,3000,8500,None)==(8500,False)
  assert g['dyn_price'](7000,3000,5000,8000.0)==(7000,False)
 finally:httpx.get=old
