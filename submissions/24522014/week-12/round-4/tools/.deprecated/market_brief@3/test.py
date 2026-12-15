import httpx
import time

def test(run, kit):
    real_get=httpx.get
    real_time=time.time
    class R:
        def __init__(s,d,c=200):
            s.d=d
            s.status_code=c
        def json(s):
            return s.d
    state={}
    def fake_get(url,**kw):
        if url.endswith('/api/inventory'):
            return R({'units':[{'sku':'계란'},{'sku':'계란'}]})
        if url.endswith('/api/restock'):
            return R({'opens_at':state['o'],'closes_at':state['o']+180})
        return R({},404)
    httpx.get=fake_get
    try:
        for ahead,exp in [(20,30),(200,203),(540,300)]:
            state['o']=1000.0+ahead
            time.time=lambda: 1000.0
            x=run({},kit)
            assert x['restock']['open_now'] is False, x
            assert x['restock']['sleep_seconds']==exp, x
        state['o']=990.0
        x=run({},kit)
        assert x['restock']['open_now'] is True, x
        assert x['restock']['sleep_seconds']==0, x
        assert x['restock']['seconds_left']==170, x
        assert x['stock']=={'계란':2}, x
        assert x['todo'][0].startswith('restock_batch'), x
        state['o']=5000.0
        x=run({'test_last':600,'test_review':-5000},kit)
        assert x['todo'][0].startswith('forum_post') and x['todo'][1].startswith('market_review'), x
    finally:
        httpx.get=real_get
        time.time=real_time
