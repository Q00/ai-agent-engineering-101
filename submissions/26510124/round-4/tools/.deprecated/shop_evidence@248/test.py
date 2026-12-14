def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4 and isinstance(e['catalog'],dict)
 assert set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
 assert isinstance(e['service']['unresolved'],list)
