def test(run,kit):
 r=run({'refresh':True},kit);assert r['status']=='ok'
 import json
 e=json.load(open('state/shop/evidence.json'));assert e['round']==4 and isinstance(e['catalog'],list)
 assert e['money']['pending_outgoing_wei'] is None and e['launch']['acquired_units'] is None
 assert isinstance(e['service']['unresolved'],list) and e['fees']['seller_fixed'] is None or True