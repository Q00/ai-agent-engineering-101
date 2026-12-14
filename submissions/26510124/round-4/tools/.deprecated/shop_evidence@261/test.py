def test(run,kit):
 import json
 result=run({'refresh':True},kit)
 assert result['status']=='ok'
 evidence=json.load(open('state/shop/evidence.json'))
 assert evidence['round']==4
 assert isinstance(evidence['money'],dict)
 assert isinstance(evidence['catalog'],dict)
 assert isinstance(evidence['service']['unresolved'],list)
