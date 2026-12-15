import httpx, uuid
HOST='https://draws-databases-taught-plymouth.trycloudflare.com'
def check(base,text,client):
    card=client.get(base+'/.well-known/agent-card.json')
    if card.status_code!=200: return {'card_status':card.status_code}
    info=card.json()
    endpoint=(info.get('url') or base).rstrip('/')
    if endpoint not in (base,base+'/a2a',base+'/message'): endpoint=base
    mid=uuid.uuid4().hex
    body={'jsonrpc':'2.0','id':mid,'method':'message/send','params':{'message':{'kind':'message','role':'user','messageId':mid,'parts':[{'kind':'text','text':text}]}}}
    r=client.post(endpoint,json=body)
    try: payload=r.json()
    except ValueError: payload=r.text[:500]
    return {'card_status':card.status_code,'card_name':info.get('name'),'endpoint':endpoint,'rpc_status':r.status_code,'response':payload}
def run(args,kit):
    if kit.shop_url.rstrip('/')!=HOST: return {'error':'현재 등록 주소와 권한 불일치'}
    text='정보 조회만 합니다. 구매하지 않으며 결제서는 발급하지 말아 주세요. '+str(args.get('text') or '새청무 쌀 5kg B등급 재고, 판매가와 소비기한은 얼마인가요?')[:350]
    with httpx.Client(timeout=12,follow_redirects=False) as client: return check(HOST,text,client)
