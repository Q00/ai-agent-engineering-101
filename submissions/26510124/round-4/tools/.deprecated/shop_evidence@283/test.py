def test(run,kit):
 import json
 r=run({'refresh':True},kit);assert r['status']=='ok'
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and isinstance(e['units'],list)
 assert isinstance(e['service']['unresolved'],list)
 raw=json.load(open('state/shop/evidence_raw.json'));assert 'raw' in raw and 'rpc_balance' in raw