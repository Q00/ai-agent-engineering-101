def test(run,kit):
 import json
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'))
 assert e['round']==4 and 'money' in e and 'launch' in e
 assert isinstance(e['service']['unresolved'],list)
