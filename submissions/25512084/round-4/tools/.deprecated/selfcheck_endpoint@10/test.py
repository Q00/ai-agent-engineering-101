import httpx
from types import SimpleNamespace
def test(run,kit):
    check=run.__globals__['check']; host=run.__globals__['HOST']
    def fake(req):
        assert req.url.host==host.split('//')[1]
        if req.method=='GET': return httpx.Response(200,json={'name':'다리아','url':'https://elsewhere.example'})
        assert req.url.path=='/' and b'message/send' in req.content
        return httpx.Response(200,json={'result':{'text':'11,900'}})
    with httpx.Client(transport=httpx.MockTransport(fake)) as client:
        result=check(host,'정보만',client)
        assert result['response']['result']['text']=='11,900'
    assert 'error' in run({},SimpleNamespace(shop_url='https://elsewhere.example'))
