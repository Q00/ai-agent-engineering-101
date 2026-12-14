def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json')); assert e['round']==4 and isinstance(e['units'],list) and isinstance(e['service']['unresolved'],list)
 o=json.load(open('state/shop/observed.json')); assert o['round']==4 and 'money' in o and 'raw' not in o
 raw=json.load(open('state/shop/evidence_raw.json')); assert 'raw' in raw
