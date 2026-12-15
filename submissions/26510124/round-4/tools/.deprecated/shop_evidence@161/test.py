import json
def test(run,kit):
 r=run({'refresh':True},kit); assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json')); raw=json.load(open('state/shop/evidence_raw.json'))
 assert e['round']==4 and set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
 assert set(e['fees'])=={'seller_bps','seller_fixed','buyer_bps','buyer_fixed'}
 assert isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert isinstance(raw,dict) and 'raw' in raw
 assert 'service' in e and isinstance(e['service']['unresolved'],list)