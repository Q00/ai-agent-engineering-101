def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4
 assert isinstance(e['money'],dict) and isinstance(e['fees'],dict)
 assert isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list)
 for k in ('gas_reserve_wei','pending_outgoing_wei'): assert k in e['money']
 for k in ('buyer_bps','buyer_fixed'): assert k in e['fees']
 for k in ('capital_credits','acquired_units','spent_credits'): assert k in e['launch']
