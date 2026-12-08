import httpx
from types import SimpleNamespace
def test(run,kit):
    g=run.__globals__; host=g['HOST']; check=g['check']
    def fake(req):
        assert 'https://'+req.url.host==host
        if req.method=='GET': return httpx.Response(200,json={'name':'다리아','url':host+'/a2a'})
        assert req.url.path=='/a2a' and b'message/send' in req.content and '발급하지 마세요' in req.content.decode()
        return httpx.Response(200,json={'result':{'text':'3,700'}})
    with httpx.Client(transport=httpx.MockTransport(fake)) as client: assert check(client,'eggs')['response']['result']['text']=='3,700'
    with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'url':'https://example.com'}))) as client: assert 'error' in check(client,'bulk')
    assert 'error' in run({},SimpleNamespace(shop_url='https://example.com'))
