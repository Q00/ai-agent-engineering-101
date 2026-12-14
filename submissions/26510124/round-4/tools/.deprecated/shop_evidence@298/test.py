def test(run,kit):
 r=run({'refresh':True},kit); assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json')); raw=json.load(open('state/shop/evidence_raw.json'))
 assert e['round']==4 and len(json.dumps(e))<500000
 assert 'raw' in raw and e['money']['pending_outgoing_wei'] is None
 assert e['launch']['acquired_units'] is None and e['launch']['spent_credits'] is None
 assert e['service']['unresolved'] and all(isinstance(x,dict) and 'id' in x and 'kind' in x for x in e['service']['unresolved'])