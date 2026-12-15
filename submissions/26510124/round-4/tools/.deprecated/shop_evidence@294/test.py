def test(run,kit):
 import json
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4
 assert e['money']['pending_outgoing_wei'] in (0,None)
 assert e['service']['unresolved'] and isinstance(e['service']['unresolved'][0],dict)
 assert 'reconciliation' in json.load(open('state/shop/evidence_raw.json'))