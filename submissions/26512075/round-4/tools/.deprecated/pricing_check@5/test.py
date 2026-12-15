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
 x=run(dict(base,reference_qty=2,reference_price=99999),kit); assert x['initial_price']==1345
 for cost, expected in [(5268,6322),(8491,10190),(11174,13409)]:
  args={k:v for k,v in base.items() if not k.startswith('reference_')}
  args['units']=[{'unit':'u','sku':'S','cost':cost,'list_price':20900}]
  assert run(args,kit)['initial_price']==expected
 assert run(dict(base,buyer_type='unknown'),kit)['error']=='unverified_type'
 assert run(dict(base,payment_path='unknown'),kit)['error']=='unverified_payment_path'
 assert run(dict(base,qty=2),kit)['error']=='multi_unit_checkout_allocation_unverified'
 r=run(base,kit); assert r['initial_price']>r['minimum']
 exp=r['comparison_experiments_only']; p=r['initial_price']; assert exp['plus_5_percent']['price']==(p*105+99)//100 and exp['minus_2_5_percent']['price']==(p*975+999)//1000
 assert exp['plus_5_percent']['eligible'] and not exp['minus_2_5_percent']['eligible']
 # For minimum 1 and standard price 1.2 rounded up to 2, minus rounds to 2 and is eligible.
 small=dict(base,units=[{'unit':'u','sku':'S','cost':1}],buyer_type='customer',market_fee_bps=0,network_fee_credits=0,reference_price=1)
 z=run(small,kit); assert z['minimum']==2 and z['initial_price']==3 and not z['comparison_experiments_only']['minus_2_5_percent']['eligible'] is False
