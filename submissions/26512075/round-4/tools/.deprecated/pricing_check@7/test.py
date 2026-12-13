def test(run,kit):
 base={'sku':'S','qty':1,'units':[{'unit':'u','sku':'S','cost':1000,'status':'available'}],'buyer_type':'agent','payment_path':'r4-checkout/1','verification_source':'synthetic test only','market_fee_bps':100,'network_fee_credits':210}
 for typ,m in [('agent',1341),('customer',1333)]:
  b=dict(base,buyer_type=typ)
  for delta in (-1,0,1):
   r=run(dict(b,offer=m+delta),kit)
   assert r['minimum']==m and r['offer_meets_minimum']==(delta>=0)
   assert r['discount_room']==max(0,delta) and r['shortfall']==max(0,-delta)
 for p in (1399,1400):
  r=run(dict(base,offer=p),kit)
  assert r['market_fee']==p//100 and r['net_profit']==p-p//100-210-1000
 assert run(dict(base,units=[]),kit)['error']=='stock_or_sku_mismatch'
 for changes in ({'sku':'OTHER'},{'status':'sold'},{'expires_at':0},{'kind':'food'}):
  assert run(dict(base,units=[dict(base['units'][0],**changes)]),kit)['error']=='stock_or_sku_mismatch'
 for bad in (None,0,-1,True,1.5,'1000'):
  r=run(dict(base,units=[dict(base['units'][0],cost=bad)]),kit)
  assert r['error']=='invalid_actual_cost' and 'initial_price' not in r
 u=dict(base['units'][0]); del u['cost']
 assert run(dict(base,units=[u]),kit)['error']=='invalid_actual_cost'
 for typ in ('customer','agent'):
  for cost in (1,3,100,1000,2000,5268,8491,11174):
   b=dict(base,buyer_type=typ,units=[dict(base['units'][0],cost=cost)])
   r=run(b,kit); alpha=r['alpha_bps']; m=r['minimum']
   assert alpha>=2000 and (alpha-2000)%50==0
   assert r['initial_price']==(cost*(10000+alpha)+9999)//10000 and r['initial_price']>m
   if alpha>2000: assert (cost*(10000+alpha-50)+9999)//10000<=m
   factor=1110 if typ=='customer' else 1118
   assert (m-m//100-210)*1000>=cost*factor
   assert ((m-1)-(m-1)//100-210)*1000<cost*factor
 r=run(base,kit)
 for extra in ({'list_price':999999},{'reference_price':2000,'reference_verified':True,'reference_source':'irrelevant'}):
  x=run(dict(base,**extra),kit)
  assert x['initial_price']==r['initial_price'] and x['alpha_bps']==r['alpha_bps']
 x=run(dict(base,buyer_type='customer'),kit)
 assert x['initial_price']==1335 and x['alpha_bps']==3350
 assert run(dict(base,buyer_type='unknown'),kit)['error']=='unverified_type'
 assert run(dict(base,verification_source=''),kit)['error']=='unverified_type'
 assert run(dict(base,payment_path='unknown'),kit)['error']=='unverified_payment_path'
 assert run(dict(base,qty=2),kit)['error']=='multi_unit_checkout_allocation_unverified'
 exp=r['comparison_experiments_only']; p=r['initial_price']
 assert exp['plus_5_percent']['price']==(p*105+99)//100
 assert exp['minus_2_5_percent']['price']==(p*975+999)//1000
 for e in exp.values(): assert e['eligible']==(e['price']>r['minimum'])
 b=dict(base,units=[{'unit':'u','sku':'S','cost':100}],market_fee_bps=0,network_fee_credits=9)
 x=run(b,kit)
 assert x['minimum']==121 and x['initial_price']==122 and x['alpha_bps']==2150
 assert x['comparison_experiments_only']['minus_2_5_percent']=={'price':119,'eligible':False}
 b=dict(base,units=[{'unit':'u','sku':'S','cost':100}],buyer_type='customer',market_fee_bps=0,network_fee_credits=7)
 x=run(b,kit)
 assert x['minimum']==118 and x['initial_price']==120
 assert x['comparison_experiments_only']['minus_2_5_percent']=={'price':117,'eligible':False}
