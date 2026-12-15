def test(run,kit):
 r=run({},kit);a,b,c=[x['body']['params']['message'] for x in r['turns']];assert a['contextId']==b['contextId']==c['contextId']
 r=run({'mode':'concurrent','count':3},kit);m=[x['body']['params']['message'] for x in r['turns']];assert len(m)==3 and len({x['contextId'] for x in m})==3
