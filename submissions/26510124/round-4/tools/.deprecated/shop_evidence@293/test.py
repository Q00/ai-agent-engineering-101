def test(run,kit):
 import json
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4
 assert isinstance(e['service']['unresolved'],list)
 assert e['money']['pending_outgoing_wei'] is None or isinstance(e['money']['pending_outgoing_wei'],int)
 assert 'reconciliation' in json.load(open('state/shop/evidence_raw.json'))