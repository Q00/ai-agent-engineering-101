def test(run,kit):
 base={'sku':'S','qty':1,'units':[{'unit':'u','sku':'S','cost':1000}],'buyer_type':'agent','payment_path':'r4-checkout/1','verification_source':'test only','market_fee_bps':100,'network_fee_credits':210,'reference_sku':'S','reference_qty':1,'reference_price':1000,'reference_verified':True,'reference_source':'example settled trade'}
 for typ,m in [('agent',1341),('customer',1333)]:
  b=dict(base,buyer_type=typ); r=run(dict(b,offer=m),kit); assert r['minimum']==m and r['discount_room']==0 and r['shortfall']==0 and r['offer_meets_minimum']
  r=run(dict(b,offer=m-1),kit); assert not r['offer_meets_minimum'] and r['shortfall']==1 and r['discount_room']==0
 for p in (1399,1400):
  r=run(dict(base,offer=p),kit); assert r['market_fee']==p//100 and r['net_profit']==p-p//100-210-1000
 assert run(dict(base,units=[]),kit)['error']=='stock_or_sku_mismatch'
 assert run(dict(base,units=[{'unit':'u','sku':'OTHER','cost':1000}]),kit)['error']=='stock_or_sku_mismatch'
 assert run(dict(base,offer=1340),kit)['shortfall']==1
 for bad in ({'reference_qty':2},{'reference_sku':'OTHER'},{'reference_price':0},{'reference_verified':False},{'reference_source':''}):
  x=run(dict(base,**bad),kit); assert x['initial_price_error']=='reference_unverified_or_mismatch' and 'initial_price' not in x
 x=run(dict(base,reference_price=2000),kit); assert x['initial_price']==2400 and x['alpha_bps']==2000
 for ref in (1,3,100,1000,2000):
  r=run(dict(base,reference_price=ref),kit); alpha=r['alpha_bps']; assert alpha>=2000 and (alpha-2000)%50==0 and r['initial_price']>r['minimum']
  if alpha>2000: assert (ref*(10000+alpha-50)+9999)//10000<=r['minimum']
 assert run(dict(base,buyer_type='unknown'),kit)['error']=='unverified_type'
 assert run(dict(base,payment_path='unknown'),kit)['error']=='unverified_payment_path'
 assert run(dict(base,qty=2),kit)['error']=='multi_unit_checkout_allocation_unverified'
 r=run(base,kit); exp=r['comparison_experiments_only']; p=r['initial_price']; assert exp['plus_5_percent']['price']==(p*105+99)//100 and exp['minus_2_5_percent']['price']==(p*975+999)//1000
 for e in exp.values(): assert e['eligible']==(e['price']>r['minimum'])
