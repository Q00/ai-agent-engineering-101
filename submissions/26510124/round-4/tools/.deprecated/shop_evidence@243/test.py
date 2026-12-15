def test(run,kit):
    r=run({'refresh':True},kit)
    assert r['status']=='ok'
    import json
    e=json.load(open('state/shop/evidence.json'))
    assert e['round']==4 and isinstance(e['catalog'],dict) and len(e['catalog'])<=96
    assert set(e['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
    assert set(e['launch'])=={'capital_credits','acquired_units','spent_credits'}
    assert isinstance(e['service']['unresolved'],list)
