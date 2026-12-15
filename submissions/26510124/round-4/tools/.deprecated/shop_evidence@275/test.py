def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4 and isinstance(e['money'],dict)
 assert isinstance(e['fees'],dict) and isinstance(e['rules'],dict)
 assert isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list)
 assert 'raw' in json.load(open('state/shop/evidence_raw.json'))