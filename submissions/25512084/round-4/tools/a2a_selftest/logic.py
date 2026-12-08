import httpx,uuid
from urllib.parse import urlparse,urljoin

def paths(base,card):
    url=urljoin(base+'/',card.get('url') or '/')
    a,b=urlparse(base),urlparse(url)
    if a.scheme!='https' or b.scheme!='https' or a.netloc!=b.netloc:raise ValueError('카드 주소 불일치')
    if not b.path:url=base+'/'
    return list(dict.fromkeys([url,base+'/',base+'/a2a']))

def texts(x):
    if isinstance(x,dict):
        if x.get('kind')=='text' and isinstance(x.get('text'),str):yield x['text']
        for y in x.values():yield from texts(y)
    elif isinstance(x,list):
        for y in x:yield from texts(y)

def run(args,kit):
    base=kit.shop_url.rstrip('/')
    if args.get('url') and args['url'].rstrip('/')!=base:return {'card_error':'내 공개 주소만 허용합니다.'}
    out={}
    try:
        r=httpx.get(base+'/.well-known/agent-card.json',timeout=8,follow_redirects=False)
        out['card_status']=r.status_code;r.raise_for_status();card=r.json();out['card_name']=card.get('name');urls=paths(base,card)
    except Exception as e:
        out['card_error']=str(e)[:240];return out
    q='[자가진단: 정보 조회 전용, 구매 의사 없음] '+str(args.get('text') or '판매 중인 재고와 가격만 알려주세요.')[:600]+' 결제서는 발급하지 마세요.'
    p={'jsonrpc':'2.0','id':1,'method':'message/send','params':{'message':{'kind':'message','role':'user','parts':[{'kind':'text','text':q}],'messageId':'self-'+uuid.uuid4().hex}}}
    out['attempts']=[]
    try:
        for url in urls:
            r=httpx.post(url,json=p,timeout=12,follow_redirects=False)
            out['attempts'].append([urlparse(url).path,r.status_code]);out['rpc_status']=r.status_code
            if r.status_code in (404,405):continue
            r.raise_for_status();j=r.json();res=j.get('result') or {};out['reply']='\n'.join(texts(res))[:1800];out['state']=(res.get('status') or {}).get('state');out['has_checkout_jwt']='checkout_jwt' in str(res)
            if j.get('error'):out['rpc_error']=str(j['error'])[:240]
            break
    except Exception as e:out['rpc_error']=str(e)[:240]
    return out
