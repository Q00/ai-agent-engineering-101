import time
def test(run,kit):
    m=run.__globals__['_m']();old=m.httpx.Client;oldlog=m.log;m.log=lambda x:None
    class R:
        def __init__(s,x):s.x=x
        def json(s):return s.x
    class C:
        def __init__(s,**k):pass
        def __enter__(s):return s
        def __exit__(s,*a):pass
        def get(s,url,**k):
            if 'inventory' in url:return R({'units':[{'sku':'G02f9f99c','unit':'u','name':'한상궁 총각김치 2kg','grade':'C','cost':10000,'list_price':14500,'expires_at':time.time()+36000}]})
            return R({'items':[{'sku':'G02f9f99c','name':'한상궁 총각김치 2kg'}]})
    class K:
        market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
        def token(s,r):return 't'
        def sign_jwt(s,p,r):return 'signed'
    try:
        m.httpx.Client=C;k=K()
        r=run({'text':'한상궁 총각김치 2kg 1개 구매하겠습니다. 결제서 주세요','task_id':'t'},k)
        assert r.get('data',{}).get('item')=='G02f9f99c'
        r=run({'text':'총각김치 5kg 1개 구매하겠습니다. 결제서 주세요','task_id':'t'},k)
        assert 'data' not in r
    finally:m.httpx.Client=old;m.log=oldlog
