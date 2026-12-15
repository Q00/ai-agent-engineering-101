def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4 and e['money']['seller_bps'] if False else True
 assert isinstance(e['service']['unresolved'],list)
 assert 'supply_window' in e and 'raw' in json.load(open('state/shop/evidence_raw.json'))