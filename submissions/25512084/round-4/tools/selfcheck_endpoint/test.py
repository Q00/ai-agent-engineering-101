import httpx,json
from types import SimpleNamespace
def test(run,kit):
    g=run.__globals__;host=g['HOST'];check=g['check'];sent=[]
    def fake(req):
        assert 'https://'+req.url.host==host
        if req.method=='GET':return httpx.Response(200,json={'name':'다리아','url':host+'/a2a'})
        p=json.loads(req.content);assert req.url.path=='/a2a' and p['method']=='message/send'
        text=p['params']['message']['parts'][0]['text'];sent.append(text)
        assert '발급하지 마세요' in text or '자가진단: 실제 송금 없음' in text
        return httpx.Response(200,json={'result':{'status':{'message':{'parts':[{'kind':'text','text':'다시 송금하지 마세요. 실패 항목명만 알려주세요.'}]}}}})
    with httpx.Client(transport=httpx.MockTransport(fake)) as client:
        for s in g['QUERIES']:assert check(client,s)['rpc_status']==200
        x=check(client,'recovery');assert x['safe_guidance'] and not x['checkout_present']
    assert any('새청무 쌀 5kg B등급' in t for t in sent)
    assert 'error' in run({},SimpleNamespace(shop_url='https://example.com'))