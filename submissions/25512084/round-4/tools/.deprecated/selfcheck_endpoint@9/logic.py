import httpx, uuid
from urllib.parse import urlsplit
HOST='deviation-tribune-methods-comic.trycloudflare.com'
def probe(args, kit, transport=None):
    root='https://'+HOST
    base=(args.get('url') or kit.shop_url or '').rstrip('/')
    if base!=root: return {'ok':False,'error':'등록된 상점 주소만 허용','base':base}
    out={'base':base}
    with httpx.Client(timeout=15, follow_redirects=False, transport=transport) as c:
        try:
            r=c.get(base+'/.well-known/agent-card.json'); out['card_status']=r.status_code
            r.raise_for_status(); j=r.json()
            endpoint=j.get('url') or base+'/'
            p=urlsplit(endpoint)
            if p.scheme!='https' or p.netloc!=HOST: raise ValueError('카드의 A2A 주소가 현재 등록 호스트와 다릅니다.')
            out['card']={'name':j.get('name'),'url':endpoint,'skills':[s.get('id') for s in (j.get('skills') or []) if isinstance(s,dict)]}
        except Exception as e:
            out['card_error']=str(e); out['ok']=False; return out
        text=args.get('text') or '현재 판매 중인 상품의 등급과 가격만 알려주세요. 구매나 결제서는 요청하지 않습니다.'
        body={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'message':{'role':'user','messageId':str(uuid.uuid4()),'parts':[{'kind':'text','text':text}]}}}
        try:
            r=c.post(endpoint,json=body); out['rpc_status']=r.status_code; out['rpc_text']=r.text[:8000]
            r.raise_for_status(); v=r.json(); out['ok']='result' in v and 'error' not in v
        except Exception as e:
            out['rpc_error']=str(e); out['ok']=False
    return out

def run(args,kit):
    return probe(args,kit)
