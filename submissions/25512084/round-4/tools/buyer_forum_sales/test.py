import json
import httpx
from unittest.mock import patch

def test(run,kit):
    posts=[{'id':1,'ts':1,'text':'둥굴레차는 샀지만, 계란 20구는 못 구했어요.'},{'id':2,'ts':2,'text':'계란 20구 잘 샀어요.'},{'id':3,'ts':3,'text':'단팥빵 재고가 없어서 아쉬웠어요.'}]
    seen=[]
    def handler(r):
        seen.append(r.method)
        if r.method=='GET':
            assert r.url.params['role']=='buyer'
            return httpx.Response(200,json=posts)
        assert r.headers['authorization'].startswith('Bearer ')
        assert json.loads(r.content)['thread']==1
        return httpx.Response(200,json={'id':4})
    client_type=httpx.Client
    def factory(**kwargs): return client_type(transport=httpx.MockTransport(handler),**kwargs)
    with patch.object(httpx,'Client',side_effect=factory):
        assert [p['id'] for p in run({},kit)['buyer_posts']]==[3,2,1]
        rows=run({'unmet':True,'keywords':['계란']},kit)['buyer_posts']
        assert [p['id'] for p in rows]==[1] and rows[0]['evidence']==['계란 20구는 못 구했어요']
        assert not run({'unmet':True,'keywords':['둥굴레차']},kit)['buyer_posts']
        assert run({'thread':1,'text':'재고 문의 감사합니다.'},kit)['ok']
    assert seen==['GET','GET','GET','POST']
    return {'ok':True}
