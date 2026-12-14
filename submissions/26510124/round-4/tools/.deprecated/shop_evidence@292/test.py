def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json')); raw=json.load(open('state/shop/evidence_raw.json'))
 assert e['round']==4 and 'money' in e and isinstance(e['service']['unresolved'],list)
 assert raw['reconciliation']['complete'] is False or e['launch']['acquired_units']==0
 assert isinstance(e['errors'],list)
