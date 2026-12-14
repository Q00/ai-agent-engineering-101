import json
def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4
 assert isinstance(e['money']['balance_wei'],(int,type(None)))
 assert all(k in e['money'] for k in ('gas_reserve_wei','pending_outgoing_wei'))
 assert all(k in e['fees'] for k in ('buyer_bps','buyer_fixed'))
 assert all(k in e['rules'] for k in ('storage_per_day_bps','goods_hold_seconds'))
 assert all(k in e for k in ('storage_due_credits','forum_due_credits','next_supply_at'))
 assert all(k in e['launch'] for k in ('capital_credits','acquired_units','spent_credits'))
 assert 'raw' in json.load(open('state/shop/evidence_raw.json'))