import time
def test(run,kit):
    g=run.__globals__;m=g['_m']();old=m.httpx.Client;oldlog=m.log;m.log=lambda x:None
    ex=int(time.time()+20*3600);ex2=int(time.time()+40*3600)
    class R:
        def __init__(s,x):s.x=x
        def json(s):return s.x
    class C:
        def __init__(s,**k):pass
        def __enter__(s):return s
        def __exit__(s,*a):pass
        def get(s,url,**k):
            if 'inventory' in url:return R({'units':[{'sku':'G159be1f8','unit':'u1','grade':'C','cert':{'grade':None},'cost':1629,'list_price':3950,'expires_at':ex},{'sku':'G3c4127d8','unit':'u2','grade':'B','cert':{'grade':'B'},'cost':2738,'list_price':7700,'expires_at':ex2},{'sku':'G08f8a849','unit':'u3','grade':'A','cert':{'grade':'A'},'cost':13121,'list_price':20900,'expires_at':ex2},{'sku':'Gab7c8b3d','unit':'u4','grade':'C','cert':{'grade':'C'},'cost':7307,'list_price':12900,'expires_at':ex}]})
            return R({'items':[{'sku':'G159be1f8','name':'[반찬천국] 취나물'},{'sku':'G3c4127d8','name':'2026년 햅쌀 국산 백미 쌀 2kg 소포장'},{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg / 상등급'},{'sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구'}]})
    class K:
        market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
        def token(s,r):return 't'
        def sign_jwt(s,p,r):s.payload=p;return 'signed'
    try:
        m.httpx.Client=C;k=K()
        r=run({'text':'새청무 5kg 주세요','task_id':'b'},k)
        assert 'data' not in r and 'G3c4127d8' not in r['reply']
        r=run({'text':'새청무 5kg 구매하고 싶습니다. 결제서 주세요','task_id':'b'},k)
        assert r.get('data',{}).get('item')=='G08f8a849' and r['data']['price']==15900
        r=run({'text':'취나물 정보 알려주세요','task_id':'t'},k)
        assert r['state']=='input_required' and 'data' not in r
        r=run({'text':'계란 20구 구매할게요 결제서 주세요','task_id':'e'},k)
        assert r.get('data',{}).get('item')=='Gab7c8b3d' and r['data']['price']==6500
        r=run({'text':'취나물 G159be1f8 1700크레딧 구매하고 싶습니다. 결제서 주세요','task_id':'t'},k)
        assert r.get('data',{}).get('price')==1700 and k.payload['price']==1700
        r=run({'text':'계란 20구 조건 확인되면 살게요','task_id':'e'},k)
        assert 'data' not in r
    finally:
        m.httpx.Client=old;m.log=oldlog
