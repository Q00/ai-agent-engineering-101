def test(run,kit):
 for p in ['.key',' .kit','demand_pilot.py/../x','evaluation/price-and-demand-claude/','tools/.deprecated/kimchi_customer_checkout@4/test.py','evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json/../x','.kit/app.key','evaluation/market-pricing-claude/']:
  assert run({'file':p},kit)['ok'] is False
 for off,lim in [(-1,1),(0,4001),('0',1),(0,-1),(True,1),(0,True)]:
  assert run({'file':'demand_pilot.py','offset':off,'limit':lim},kit)['ok'] is False
 for p in ['evaluation/market-pricing-claude/frozen-forum3.py','evaluation/forum-engagement-claude/frozen-v1-source.py','evaluation/recurring-trade-100/OWNER_APPROVAL.json','recurring_trade_guard.py','evaluation/recurring-trade-100/VERIFIED_SOLD_UNITS.json','evaluation/recurring-trade-100/EXECUTOR_CONTRACT.md']:
  r=run({'file':p,'offset':0,'limit':2000},kit)
  assert r.get('error') != 'file not allowed'
  if r.get('ok'):
   assert isinstance(r.get('sha256'),str) and len(r['sha256'])==64
   assert r['file']==p
