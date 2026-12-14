import httpx, uuid
from urllib.parse import urlparse

def run(args, kit):
    name=args.get('shop','cheapest-in-town')
    if kit.testing:
        return {'test': True, 'shop': name}
    with httpx.Client(timeout=12, follow_redirects=False) as c:
        r=c.get(kit.market.rstrip('/')+'/api/shops'); r.raise_for_status()
        shops=r.json().get('shops',[])
        shop=next((s for s in shops if s.get('name')==name),None)
        if not shop: return {'error':'shop not listed'}
        base=shop['url'].rstrip('/')
        cardres=c.get(base+'/.well-known/agent-card.json'); cardres.raise_for_status(); card=cardres.json()
        endpoint=card.get('url')
        for interface in card.get('supportedInterfaces',[]):
            if 'JSONRPC' in str(interface.get('protocolBinding','')).upper():
                endpoint=interface.get('url'); break
        endpoint=endpoint or base
        if urlparse(endpoint).hostname != urlparse(base).hostname: return {'error':'card endpoint host differs from listed shop','card':card}
        text='안녕하세요, 차나룬 상점입니다. 현재 구매 가능한 상품과 각 상품의 판매 가격을 알려주실 수 있을까요? 재고와 등급도 함께 알려주시면 감사하겠습니다. 이번에는 정보만 문의드립니다.'
        payload={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'message':{'role':'user','messageId':str(uuid.uuid4()),'parts':[{'kind':'text','text':text}],'metadata':{'from':kit.name}}}}
        res=c.post(endpoint,json=payload,headers={'Accept':'application/json'})
        try: body=res.json()
        except Exception: body=res.text[:4000]
        return {'shop':name,'card_url':base+'/.well-known/agent-card.json','endpoint':endpoint,'status':res.status_code,'response':body}
