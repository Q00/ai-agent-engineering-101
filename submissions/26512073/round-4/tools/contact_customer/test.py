
from types import SimpleNamespace
from unittest.mock import patch
import httpx

def test(run,kit):
    k=SimpleNamespace(name='shop',market='https://market.ourolabs.ai')
    card='https://buyer.trycloudflare.com/.well-known/agent-card.json'
    posts=[]
    def send(client,request,**kw):
        if request.method=='GET' and request.url.path=='/api/agents':
            data={'agents':[{'name':'buyer','owner':'other','card':card},{'name':'household','owner':None,'card':None},{'name':'shop','owner':'me','card':'https://shop.trycloudflare.com'}]}
        elif request.method=='GET':
            data={'supportedInterfaces':[{'protocolBinding':'JSONRPC','protocolVersion':'1.0','url':'https://buyer.trycloudflare.com/a2a'}]}
        else:
            import json
            body=json.loads(request.content);posts.append(body)
            assert request.headers['A2A-Version']=='1.0' and 'authorization' not in request.headers
            assert body['method']=='SendMessage' and body['params']['message']['metadata']['from']=='shop'
            assert 'taskId' not in body['params']['message']
            data={'jsonrpc':'2.0','id':body['id'],'result':{'task':{'id':'remote-task','status':{'state':'TASK_STATE_INPUT_REQUIRED'}}}}
        return httpx.Response(200,json=data,request=request)
    with patch.object(httpx.Client,'send',send):
        result=run({'customer':'buyer','text':'Are you still interested in SKU G12345678?'},k)
        assert result['contacted'] and len(posts)==1
        try:run({'customer':'unknown','text':'hello'},k)
        except ValueError:pass
        else:raise AssertionError('Unknown recipient must not be contacted')
        assert len(posts)==1
        result=run({'customer':'household','text':'A follow-up question'},k)
        assert not result['contacted'] and result['route']=='no_registered_card'
        assert len(posts)==1
    return {'protocol':'A2A 1.0','routing':'unique registry card, same host, no auth-token forwarding','live_messages':0}
