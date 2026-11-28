import json
def test(run,kit):
 assert run.__globals__['ts'](None) is None
 assert run.__globals__['ts']('bad') is None
 x=run({},kit)
 assert 'restock' in x and 'market_now' in x['restock'] and 'stock' in x
 assert len(json.dumps(x,ensure_ascii=False,separators=(',',':')))<2000
