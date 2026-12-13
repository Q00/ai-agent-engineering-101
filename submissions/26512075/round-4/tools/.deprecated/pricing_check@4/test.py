def test(run,kit):
 base={'sku':'S','qty':1,'units':[{'unit':'u','sku':'S','cost':1000}],'buyer_type':'agent','payment_path':'r4-checkout/1','verification_source':'test only','market_fee_bps':100,'network_fee_credits':210,'reference_sku':'S','reference_qty':1,'reference_price':1000}
 for typ,m in [('agent',1341),('customer',1333)]:
  b=dict(base,buyer_type=typ); r=run(dict(b,offer=m),kit); assert r['minimum']==m and r['discount_room']==0 and r['shortfall']==0 and r['offer_meets_minimum']
  r=run(dict(b,offer=m-1),kit); assert not r['offer_meets_minimum'] and r['shortfall']==1 and r['discount_room']==0
 for p in (1399,1400):
  r=run(dict(base,offer=p),kit); assert r['market_fee']==p//100 and r['net_profit']==p-p//100-210-1000
 assert run(dict(base,units=[]),kit)['error']=='stock_or_sku_mismatch'
 assert run(dict(base,units=[{'unit':'u','sku':'OTHER','cost':1000}]),kit)['error']=='stock_or_sku_mismatch'
 assert run(dict(base,offer=1340),kit)['shortfall']==1
 assert run(dict(base,reference_qty=2),kit)['initial_price_error']=='invalid_reference'
 assert run(dict(base,buyer_type='unknown'),kit)['error']=='unverified_type'
 assert run(dict(base,payment_path='unknown'),kit)['error']=='unverified_payment_path'
 assert run(dict(base,qty=2),kit)['error']=='multi_unit_checkout_allocation_unverified'
 assert run(base,kit)['initial_price']>run(base,kit)['minimum']
