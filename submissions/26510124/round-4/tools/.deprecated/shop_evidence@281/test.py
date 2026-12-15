def test(run,kit):
 import json
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4
 assert isinstance(e['money'],dict) and isinstance(e['catalog'],dict) and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list)
 raw=json.load(open('state/shop/evidence_raw.json'));assert 'raw' in raw and 'normalized_sources' in raw