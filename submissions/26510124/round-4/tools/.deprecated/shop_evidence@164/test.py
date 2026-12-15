import json
def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert len(open('state/shop/evidence.json').read())<500000
 assert set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
 assert set(e['fees'])=={'seller_bps','seller_fixed','buyer_bps','buyer_fixed'}
 assert isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert all(isinstance(x,str) for x in e['service']['unresolved'])