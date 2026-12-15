def test(run,kit):
 r=run({},kit)
 assert len(r['turns'])==3
 a,b,c=[x['body']['params']['message'] for x in r['turns']]
 assert a['contextId']==b['contextId']==c['contextId'] and len({a['messageId'],b['messageId'],c['messageId']})==3 and all('taskId' not in m for m in (a,b,c))
