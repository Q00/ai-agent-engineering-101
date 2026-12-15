import httpx,uuid
from urllib.parse import urljoin,urlparse

def texts(x):
    if isinstance(x,dict):
        if x.get('kind')=='text' and isinstance(x.get('text'),str): yield x['text']
        for y in x.values(): yield from texts(y)
    elif isinstance(x,list):
        for y in x: yield from texts(y)

def run(args,kit):
    base=kit.shop_url.rstrip('/')
    if urlparse(base).hostname!='important-phase-till-disco.trycloudflare.com': return {'error':'현재 주소 불일치'}
    r=httpx.get(base+'/.well-known/agent-card.json',timeout=10);r.raise_for_status(); card=r.json()
    url=urljoin(base+'/',card.get('url') or '/')
    if urlparse(url).netloc!=urlparse(base).netloc or urlparse(url).scheme!='https': return {'error':'카드 주소 불일치'}
    q='다담 된장 청국장 양념 3개 골라담기 C등급 재고와 가격, 소비기한만 알려주세요.'
    p={'jsonrpc':'2.0','id':1,'method':'message/send','params':{'message':{'kind':'message','role':'user','parts':[{'kind':'text','text':q}],'messageId':'self-'+uuid.uuid4().hex}}}
    r=httpx.post(url,json=p,timeout=20);r.raise_for_status();j=r.json();res=j.get('result') or {}
    return {'card_name':card.get('name'),'status':r.status_code,'reply':'\n'.join(texts(res))[:2000],'has_checkout_jwt':'checkout_jwt' in str(res),'rpc_error':j.get('error')}
