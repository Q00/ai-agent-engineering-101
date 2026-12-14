def test(run,kit):
 import json
 x=json.loads(run({},kit)); assert len(json.dumps(x,ensure_ascii=False))<1800 and 'settle_total' in x and 'seq' in x
