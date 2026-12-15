import json

def test(run,kit):
    bounds={'skus':{'S':{'unit':'u','grade':'A','offered_warranty_hours':0,'all_in_cost_credits':5}},'ledger':{'url':'https://x'}}
    def fake_readj(p):
        if p=='adaptive_price_bounds.json':return bounds
        raise FileNotFoundError()
    class R:
        def json(self):return []
    class H:
        def get(self,*a,**k):return R()
    run.__globals__['readj']=fake_readj;run.__globals__['httpx']=H()
    class K:
        market='https://m';shop_url='https://s'
        def token(self,r):return 't'
    z=run({'bounds_file':'adaptive_price_bounds.json','now':100},K())
    assert z['state']=='ok' and z['prices']==[]