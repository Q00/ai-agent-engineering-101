import json
def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and isinstance(e['units'],list)
 assert all(k in e['money'] for k in ('balance_wei','gas_reserve_wei','pending_outgoing_wei'))
 assert all(k in e['fees'] for k in ('buyer_bps','buyer_fixed'))
 assert all(k in e['rules'] for k in ('storage_per_day_bps','goods_hold_seconds'))
 assert 'storage_due_credits' in e and 'forum_due_credits' in e and 'next_supply_at' in e
 assert 'raw' in json.load(open('state/shop/evidence_raw.json'))