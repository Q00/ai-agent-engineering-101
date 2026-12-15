import time

def test(run,kit):
 def base(qty=1):
  us=[{'unit':'u'+str(i),'sku':'S','cost':1000,'status':'available'} for i in range(qty)]
  return {'sku':'S','qty':qty,'units':us,'buyer_type':'agent','payment_path':'r4-checkout/1','verification_source':'synthetic test only','market_fee_bps':100,'network_fee_credits':210}
 for qty,cost in ((1,1000),(2,2000)):
  b=base(qty)
  for typ,m in [('agent',(1341 if qty==1 else 2470)),('customer',(1333 if qty==1 else 2454))]:
   b['buyer_type']=typ
   r=run(dict(b,offer=m),kit)
   assert r['minimum']==m and r['offer_meets_minimum'] and r['cost']==cost
   assert r['net_profit']==m-m//100-210-cost
   assert run(dict(b,offer=m-1),kit)['shortfall']==1
   assert run(dict(b,offer=m+1),kit)['discount_room']==1
 r=run(dict(base(2),offer=2500),kit)
 assert r['unit_costs']==[1000,1000] and r['net_profit']==2500-25-210-2000
 b=base(2); b['units']=b['units'][:1]
 assert run(b,kit)['error']=='stock_or_sku_mismatch'
 b=base(2); b['units'][1]['cost']=None
 assert run(b,kit)['error']=='invalid_actual_cost'
 b=base(1); b['units'][0].update(status='sold')
 assert run(b,kit)['error']=='stock_or_sku_mismatch'
 b=base(1); b['units'][0].update(expires_at=0)
 assert run(b,kit)['error']=='stock_or_sku_mismatch'
