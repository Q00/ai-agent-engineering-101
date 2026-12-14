def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4
 assert e['money']['pending_outgoing_wei'] is None or isinstance(e['money']['pending_outgoing_wei'],int)
 assert e['launch']['acquired_units'] is None or isinstance(e['launch']['acquired_units'],int)
 assert e['launch']['spent_credits'] is None or isinstance(e['launch']['spent_credits'],int)
 assert 'reconciliation' in json.load(open('state/shop/evidence_raw.json'))