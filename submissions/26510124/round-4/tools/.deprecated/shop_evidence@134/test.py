import json

def test(run,kit):
    r=run({'refresh':True},kit)
    assert r['status']=='ok'
    e=json.loads(open('state/shop/evidence.json').read())
    assert e['round']==4 and isinstance(e['money'],dict)
    for k in ('gas_reserve_wei','pending_outgoing_wei'): assert k in e['money']
    for k in ('buyer_bps','buyer_fixed'): assert k in e['fees']
    for k in ('storage_due_credits','forum_due_credits','next_supply_at'): assert k in e
