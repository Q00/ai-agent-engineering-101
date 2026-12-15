def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4 and isinstance(e['money'],dict)
 assert isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list)
 assert all(k in e['money'] for k in ('gas_reserve_wei','pending_outgoing_wei'))
 assert all(k in e['fees'] for k in ('buyer_bps','buyer_fixed'))
 assert 'capital_credits' in e['launch']
