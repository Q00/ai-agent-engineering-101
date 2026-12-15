import json
def test(run,kit):
    result=run({'refresh':True,'raw_chars':20000},kit)
    assert result['status']=='ok'
    evidence=json.load(open('state/shop/evidence.json'))
    assert evidence['round']==4
    assert set(evidence['money'])=={'credit_wei','balance_wei','gas_reserve_wei','pending_outgoing_wei'}
    assert set(evidence['fees'])=={'seller_bps','seller_fixed','buyer_bps','buyer_fixed'}
    assert all(key in evidence for key in ('storage_due_credits','forum_due_credits','rules','launch','service'))
    assert 'raw' in json.load(open('state/shop/evidence_raw.json'))