import json
def test(run,kit):
 x=run({},kit)
 assert 'restock' in x and 'market_now' in x['restock'] and 'stock' in x
 assert len(json.dumps(x,ensure_ascii=False,separators=(',',':')))<2000
