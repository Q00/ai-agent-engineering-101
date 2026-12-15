def test(run,kit):
 import json
 r=run({'refresh':True},kit); assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4
 assert e['money']['pending_outgoing_wei'] is None or e['money']['pending_outgoing_wei']>=0
 assert e['launch']['acquired_units'] is None or e['launch']['acquired_units']>=0
 assert e['launch']['spent_credits'] is None or e['launch']['spent_credits']>=0
 assert 'supply_window' in e and 'opens_at' in e['supply_window']
 assert 'reconciliation' in json.load(open('state/shop/evidence_raw.json'))