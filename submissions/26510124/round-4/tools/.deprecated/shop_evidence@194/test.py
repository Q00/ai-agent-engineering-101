import json
def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4
 assert isinstance(e['money']['balance_wei'],(int,type(None))) and (e['money']['balance_wei'] is None or e['money']['balance_wei']>=0)
 for k in ('gas_reserve_wei','pending_outgoing_wei'):assert k in e['money']
 for k in ('buyer_bps','buyer_fixed'):assert k in e['fees']
 for k in ('storage_per_day_bps','goods_hold_seconds'):assert k in e['rules']
 for k in ('storage_due_credits','forum_due_credits','next_supply_at'):assert k in e
 for k in ('capital_credits','acquired_units','spent_credits'):assert k in e['launch']
 assert 'raw' in json.load(open('state/shop/evidence_raw.json'))