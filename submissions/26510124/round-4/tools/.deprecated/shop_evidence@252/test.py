def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4 and isinstance(e['money'],dict)
 assert isinstance(e['units'],list) and isinstance(e['catalog'],dict)
 assert 'unresolved' in e['service']
