import json
def test(run,kit):
 r=run({'refresh':True},kit); assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json')); raw=json.load(open('state/shop/evidence_raw.json'))
 assert e['round']==4 and isinstance(e['money'],dict) and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list) and 'raw' in raw
 assert e['money']['balance_wei'] is None or isinstance(e['money']['balance_wei'],int)
 assert json.load(open('state/shop/observed.json'))['round']==4
