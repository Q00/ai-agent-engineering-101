def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4
 assert isinstance(e['money'],dict) and isinstance(e['catalog'],dict)
 assert isinstance(e['service']['unresolved'],list)
