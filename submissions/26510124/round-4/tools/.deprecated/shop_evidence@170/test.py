def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and 'money' in e and 'launch' in e
 assert isinstance(e['units'],list);assert json.load(open('state/shop/evidence_raw.json'))['raw']
