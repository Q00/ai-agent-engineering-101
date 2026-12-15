def test(run,kit):
 import json
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and isinstance(e['units'],list) and isinstance(e['service']['unresolved'],list)
 assert len(json.dumps(e))<500000
 o=json.load(open('state/shop/observed.json'));assert 'raw' in o