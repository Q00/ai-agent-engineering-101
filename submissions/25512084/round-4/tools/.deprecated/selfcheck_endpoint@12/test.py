import httpx, json
from types import SimpleNamespace
def test(run,kit):
    g=run.__globals__; host=g['HOST']; check=g['check']; sent=[]
    def fake(req):
        assert 'https://'+req.url.host==host
        if req.method=='GET': return httpx.Response(200,json={'name':'다리아','url':host+'/a2a'})
        p=json.loads(req.content); assert req.url.path=='/a2a' and p['method']=='message/send'
        text=p['params']['message']['parts'][0]['text']; assert '발급하지 마세요' in text
        sent.append(text)
        return httpx.Response(200,json={'result':{'text':'견적'}})
    with httpx.Client(transport=httpx.MockTransport(fake)) as client:
        for s in g['QUERIES']: assert check(client,s)['rpc_status']==200
    assert any('새청무 쌀 5kg B등급' in t for t in sent) and any('취나물 C등급' in t for t in sent)
    with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'url':'https://example.com'}))) as client: assert 'error' in check(client,'bulk')
    assert 'error' in run({},SimpleNamespace(shop_url='https://example.com'))
