def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4
 assert set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
 assert all(x in e['launch'] for x in ('capital_credits','acquired_units','spent_credits'))
 assert isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list)
