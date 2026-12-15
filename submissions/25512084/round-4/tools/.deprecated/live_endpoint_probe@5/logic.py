import json, uuid
from urllib.parse import urlsplit
import httpx

HOST='jennifer-jackson-enjoying-ave.trycloudflare.com'
def run(args,kit):
    path=args.get('path') or '/'
    if path not in ('/','/a2a','/message'): return {'ok':False,'error':'invalid_path'}
    base=kit.shop_url.rstrip('/')
    p=urlsplit(base)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment or p.path: return {'ok':False,'error':'invalid_shop_url'}
    if not kit.testing and p.netloc!=HOST: return {'ok':False,'host':p.hostname,'error':'refresh_network_permission'}
    text='[자가진단: 정보 조회 전용, 구매 의사 없음] '+str(args.get('text') or '현재 재고를 알려주세요.')[:500]+' 결제서는 발급하지 마세요.'
    mid=uuid.uuid4().hex
    payload={'jsonrpc':'2.0','id':mid,'method':'message/send','params':{'message':{'role':'user','parts':[{'kind':'text','text':text}],'messageId':mid,'kind':'message'}}}
    def mock(req):
        if req.method=='GET': return httpx.Response(200,json={'name':'fixture'})
        msg=json.loads(req.content)['params']['message']['parts'][0]['text']
        assert '구매 의사 없음' in msg and '결제서는 발급하지 마세요' in msg
        if args.get('text')=='jwt fixture': return httpx.Response(200,json={'result':{'parts':[{'kind':'text','text':'sensitive'},{'kind':'data','data':{'checkout_jwt':'fixture'}}]}})
        return httpx.Response(200,json={'result':{'status':{'state':'input-required','message':{'parts':[{'kind':'text','text':'정보 확인'}]}}}})
    out={'host':p.hostname,'path':path}
    with httpx.Client(timeout=10,transport=httpx.MockTransport(mock) if kit.testing else None,follow_redirects=False) as client:
        try:
            r=client.get(base+'/.well-known/agent-card.json'); out['card_status']=r.status_code
            if r.is_success: out['card_name']=r.json().get('name')
        except (httpx.HTTPError,ValueError,AttributeError) as e: out['card_error']=type(e).__name__
        try:
            r=client.post(base+path,json=payload); out['rpc_status']=r.status_code
            if r.is_success:
                j=r.json(); result=j.get('result') or {}; status=result.get('status') or {}; msg=status.get('message') or result
                out['state']=status.get('state'); out['has_checkout_jwt']='checkout_jwt' in r.text
                if not out['has_checkout_jwt']: out['reply']='\n'.join(str(x.get('text','')) for x in msg.get('parts',[]) if isinstance(x,dict) and x.get('kind')=='text')[:1600]
                if j.get('error'): out['rpc_error_code']=j['error'].get('code')
        except (httpx.HTTPError,ValueError,AttributeError) as e: out['rpc_error']=type(e).__name__
    return out
