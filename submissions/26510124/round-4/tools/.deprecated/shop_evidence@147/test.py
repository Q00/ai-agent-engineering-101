import json
def test(run,kit):
 r=run({'refresh':True},kit); assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json')); raw=json.load(open('state/shop/evidence_raw.json'))
 assert e['round']==4 and isinstance(raw['raw'],dict)
 assert set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
 assert set(e['fees'])=={'seller_bps','seller_fixed','buyer_bps','buyer_fixed'}
 assert isinstance(e['service']['unresolved'],list)
 assert all(k in e for k in ('storage_due_credits','forum_due_credits','next_supply_at','launch'))
