import json
def test(run,kit):
    r=run({'refresh':True},kit); assert r['status']=='ok'
    e=json.loads(open('state/shop/evidence.json').read()); assert e['round']==4
    assert set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
    assert set(e['fees'])=={'seller_bps','seller_fixed','buyer_bps','buyer_fixed'}
    assert all(k in e for k in ('storage_due_credits','forum_due_credits','next_supply_at','launch'))
    assert isinstance(e['service']['unresolved'],list)
