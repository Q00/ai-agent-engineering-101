import httpx,uuid
from urllib.parse import urlparse,urljoin

def _texts(obj):
    if isinstance(obj,dict):
        if obj.get('kind')=='text' and isinstance(obj.get('text'),str):yield obj['text']
        for value in obj.values():yield from _texts(value)
    elif isinstance(obj,list):
        for value in obj:yield from _texts(value)

def _endpoint(base,card):
    url=urljoin(base+'/',card.get('url') or '/a2a')
    a,b=urlparse(base),urlparse(url)
    if a.scheme!='https' or b.scheme!='https' or a.netloc!=b.netloc:raise ValueError('카드 A2A 주소 불일치')
    return url if b.path not in ('','/') else base+'/a2a'

def run(args,kit):
    base=kit.shop_url.rstrip('/')
    if args.get('url') and args['url'].rstrip('/')!=base:return {'card_error':'내 공개 주소만 허용합니다.'}
    out={}
    try:
        r=httpx.get(base+'/.well-known/agent-card.json',timeout=8,follow_redirects=False)
        out['card_status']=r.status_code;r.raise_for_status();card=r.json();out['card_name']=card.get('name')
        url=_endpoint(base,card)
    except Exception as e:
        out['card_error']=str(e)[:160];return out
    text=str(args.get('text') or '판매 중인 재고와 가격만 알려주세요.')[:800]+' 결제서는 필요 없습니다.'
    payload={'jsonrpc':'2.0','id':1,'method':'message/send','params':{'message':{'role':'user','parts':[{'kind':'text','text':text}],'messageId':'self-'+uuid.uuid4().hex}}}
    try:
        r=httpx.post(url,json=payload,timeout=35,follow_redirects=False);out['rpc_status']=r.status_code
        j=r.json();res=j.get('result') or {};out['state']=(res.get('status') or {}).get('state');out['reply']='\n'.join(_texts(res))[:1600]
        if j.get('error'):out['rpc_error']=str(j['error'])[:240]
    except Exception as e:out['rpc_error']=str(e)[:160]
    return out
