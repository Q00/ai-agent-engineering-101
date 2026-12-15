def test(run,kit):
 r=run({},kit)
 assert len(r['turns'])==2
 a,b=[x['body']['params']['message'] for x in r['turns']]
 assert a['contextId']==b['contextId'] and a['messageId']!=b['messageId'] and 'taskId' not in a and 'taskId' not in b
