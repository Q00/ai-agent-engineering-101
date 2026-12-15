import json
def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and isinstance(e['units'],list)
 assert set(('balance_wei','gas_reserve_wei','pending_outgoing_wei'))<=set(e['money'])
 assert set(('buyer_bps','buyer_fixed'))<=set(e['fees'])
 assert set(('storage_per_day_bps','goods_hold_seconds'))<=set(e['rules'])
 assert 'storage_due_credits' in e and 'forum_due_credits' in e
 assert 'raw' in json.load(open('state/shop/evidence_raw.json'))