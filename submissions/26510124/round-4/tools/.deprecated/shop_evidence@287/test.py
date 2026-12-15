def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and isinstance(e['units'],list) and isinstance(e['service']['unresolved'],list) and 'restock_window' in e
 assert 'money' in json.load(open('state/shop/observed.json'));assert 'raw' in json.load(open('state/shop/evidence_raw.json'))