import uuid
from urllib.parse import urlsplit
import httpx
PATHS=('/', '/a2a', '/message')

def run(args, kit):
    path=args.get('path') or '/'
    if path not in PATHS:
        return {'ok':False,'error':'invalid_path'}
    base=kit.shop_url.rstrip('/')
    p=urlsplit(base)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment:
        return {'ok':False,'error':'invalid_shop_url'}
    text='[자가진단: 정보 조회 전용, 구매 의사 없음] '+str(args.get('text') or '현재 판매 가능한 재고를 알려주세요.')[:500]+' 결제서는 발급하지 마세요.'
    mid=uuid.uuid4().hex
    payload={'jsonrpc':'2.0','id':mid,'method':'message/send','params':{'message':{'role':'user','parts':[{'kind':'text','text':text}],'messageId':mid,'kind':'message'}}}
    def mock(req):
        if req.method=='GET':
            return httpx.Response(200,json={'name':'fixture'})
        import json
        msg=json.loads(req.content)['params']['message']['parts'][0]['text']
        assert '구매 의사 없음' in msg and '결제서는 발급하지 마세요' in msg
        return httpx.Response(200,json={'result':{'status':{'state':'input-required','message':{'parts':[{'kind':'text','text':'정보 확인'}]}}}})
    out={'host':p.hostname,'path':path}
    with httpx.Client(timeout=12,transport=httpx.MockTransport(mock) if kit.testing else None,follow_redirects=False) as client:
        try:
            r=client.get(base+'/.well-known/agent-card.json'); out['card_status']=r.status_code
            if r.is_success: out['card_name']=r.json().get('name')
        except (httpx.HTTPError,ValueError) as e:
            out['card_error']=type(e).__name__
        try:
            r=client.post(base+path,json=payload); out['rpc_status']=r.status_code
            if r.is_success:
                j=r.json(); result=j.get('result') or {}; status=result.get('status') or {}; msg=status.get('message') or result; parts=msg.get('parts') or []
                out['state']=status.get('state'); out['reply']='\n'.join(str(x.get('text','')) for x in parts if x.get('kind')=='text')[:1600]; out['has_checkout_jwt']='checkout_jwt' in r.text
                if j.get('error'): out['rpc_error_code']=j['error'].get('code')
        except (httpx.HTTPError,ValueError) as e:
            out['rpc_error']=type(e).__name__
    return out
