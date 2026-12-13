import httpx
from logic import URL,query,stock_view

def test(run,kit):
    now=10000
    a={'unit':'x','sku':'FR-298','name':'가정용 냉장고 298L','kind':'goods','cost':500000,'grade':'A','supplied_at':now-3600}
    b={**a,'unit':'y','name':'TV','sku':'TV','grade':'B','cost':200000}
    doc={'balance':1300000,'restock':{'open':False},'units':[a,b]}
    out=stock_view({'q':'냉장고'},doc,now,{'x':{'expires_at':now+30}})
    assert out['stock_cost']==700000 and out['matched']==1 and out['units'][0]['age_hours']==1
    assert out['units'][0]['lock']=='held' and out['units'][0]['grade']=='A'
    out=stock_view({'offset':1,'limit':1},doc,now,{'y':{'expires_at':now}})
    assert out['units'][0]['lock']=='pending_invalidation' and out['units'][0]['grade']=='B'
    assert stock_view({'limit':1},doc,now,None)['next_offset']==1
    assert stock_view({},doc,now,None)['units'][0]['lock']=='unknown'
    assert stock_view({},doc,now,{})['units'][0]['lock']=='free'
    assert stock_view({},{**doc,'balance':None},now,{})['balance'] is None
    assert not stock_view({},{**doc,'units':[a,a]},now,{})['ok']
    class K:
        def token(self,r):
            assert r=='shop'
            return 'test-only'
    def handler(req):
        assert req.method=='GET' and str(req.url)==URL and req.headers['authorization']=='Bearer test-only'
        return httpx.Response(200,json=doc)
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert query({'q':'FR-298'},K(),c)['matched']==1
    assert run({'limit':0},kit)['error']=='invalid_arguments'