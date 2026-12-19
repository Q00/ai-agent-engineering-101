def test(run,kit):
 assert run({'kind':'event','record':{'choice':'test'}},kit)['ok']
 assert run({'kind':'read'},kit)['strategy-events.jsonl'][-1]['choice']=='test'
 r=run({'mode':'record','observations':[{'sku':'G00000000'},{'sku':'G00000001'}],'strategy_event':{'choice':'batch'}},kit)
 assert r=={'ok':True,'demand_records':2,'event_records':1}
 got=run({'mode':'read'},kit)
 assert got['demand.jsonl'][-1]['sku']=='G00000001' and got['strategy-events.jsonl'][-1]['choice']=='batch'
 assert 'error' in run({'kind':'bad'},kit)
