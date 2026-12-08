def test(run,kit):
 r=run({},kit);a,b,c=[x['body']['params']['message'] for x in r['turns']];assert a['contextId']==b['contextId']==c['contextId']
 assert '정보' in a['parts'][0]['text']
 r=run({'mode':'concurrent','count':3},kit);assert len({x['body']['params']['message']['contextId'] for x in r['turns']})==3
 assert not run({'mode':'release'},kit)['released']
