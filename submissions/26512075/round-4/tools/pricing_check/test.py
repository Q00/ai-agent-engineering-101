import time

def test(run,kit):
 def base(qty=1,typ='agent',bps=100,network=210):
  us=[{'unit':'u'+str(i),'sku':'S','cost':1000,'status':'available'} for i in range(qty)]
  return {'sku':'S','qty':qty,'units':us,'buyer_type':typ,'payment_path':'r4-checkout/1','verification_source':'synthetic test only','market_fee_bps':bps,'network_fee_credits':network}
 for qty,cost in ((1,1000),(2,2000)):
  b=base(qty)
  for typ,m in [('agent',(1341 if qty==1 else 2470)),('customer',(1333 if qty==1 else 2454))]:
   b['buyer_type']=typ
   r=run(dict(b,offer=m),kit)
   assert r['minimum']==m and r['offer_meets_minimum'] and r['discount_room']==0 and r['shortfall']==0 and r['cost']==cost
   assert r['net_profit']==m-m//100-210-cost
   below=run(dict(b,offer=m-1),kit)
   assert not below['offer_meets_minimum'] and below['shortfall']==1 and below['discount_room']==0
   above=run(dict(b,offer=m+1),kit)
   assert above['discount_room']==1 and above['shortfall']==0
 r=run(dict(base(2),offer=2500),kit)
 assert r['unit_costs']==[1000,1000] and r['net_profit']==2500-25-210-2000
 # 수수료가 1크레딧 증가하는 경계에서도 수수료·순이익과 최저가 할인액을 검증.
 customer=run(dict(base(typ='customer',bps=5000,network=0),offer=2220),kit)
 assert customer['market_fee']==1110 and customer['net_proceeds']==1110 and customer['net_profit']==110 and customer['minimum']==2219 and customer['discount_room']==1
 agent=run(dict(base(typ='agent',bps=5000,network=0),offer=2236),kit)
 assert agent['market_fee']==1118 and agent['net_proceeds']==1118 and agent['net_profit']==118 and agent['minimum']==2235 and agent['discount_room']==1
 # 최저가에서는 고객·에이전트 모두 할인 여지 0, 직전 1크레딧 아래는 미달.
 for typ,m in (('customer',2219),('agent',2235)):
  b=base(typ=typ,bps=5000,network=0)
  assert run(dict(b,offer=m),kit)['discount_room']==0
  x=run(dict(b,offer=m-1),kit)
  assert x['shortfall']==1 and not x['offer_meets_minimum']
 b=base(2); b['units']=b['units'][:1]
 assert run(b,kit)['error']=='stock_or_sku_mismatch'
 b=base(2); b['units'][1]['cost']=None
 assert run(b,kit)['error']=='invalid_actual_cost'
 b=base(1); b['units'][0].update(status='sold')
 assert run(b,kit)['error']=='stock_or_sku_mismatch'
 b=base(1); b['units'][0].update(expires_at=0)
 assert run(b,kit)['error']=='stock_or_sku_mismatch'
