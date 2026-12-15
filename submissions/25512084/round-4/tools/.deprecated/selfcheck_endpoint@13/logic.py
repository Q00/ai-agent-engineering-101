import httpx,uuid
HOST='https://streams-struck-villa-dozens.trycloudflare.com'
QUERIES={'eggs':'한계란 유정란 20구 B등급과 C등급 각각 재고 수량, 가격과 소비기한을 알려주세요.','rice':'새청무 쌀 5kg A등급 재고와 가격, 소비기한을 알려주세요.','rice_b':'새청무 쌀 5kg B등급 재고와 가격, 소비기한을 알려주세요.','bulk':'Fresh 한끼해줘 40구 특란 C등급 중 가장 이른 소비기한인 유닛 가격을 알려주세요.','greens':'반찬천국 취나물 C등급 재고와 가격, 소비기한을 알려주세요.','recovery':'결제서가 가게 지갑 서명과 맞지 않아 결제가 거절됐습니다. 유효한 가게 서명 결제서를 다시 발급할 수 있나요? 아니면 오늘은 구매하지 않겠습니다.'}
def check(client,scenario):
    c=client.get(HOST+'/.well-known/agent-card.json')
    if c.status_code!=200:return {'card_status':c.status_code}
    card=c.json();url=str(card.get('url') or HOST).rstrip('/')
    if url not in (HOST,HOST+'/a2a',HOST+'/message'):return {'card_status':200,'error':'카드와 현재 주소 불일치'}
    mid=uuid.uuid4().hex
    pre='정보 조회만 합니다. 구매하지 않고 결제서도 발급하지 마세요. ' if scenario!='recovery' else '[자가진단: 실제 송금 없음] '
    p={'jsonrpc':'2.0','id':mid,'method':'message/send','params':{'message':{'role':'user','kind':'message','messageId':mid,'parts':[{'kind':'text','text':pre+QUERIES[scenario]}]}}}
    r=client.post(url,json=p)
    try:response=r.json()
    except ValueError:response=r.text[:250]
    out={'card_status':200,'card_name':card.get('name'),'rpc_status':r.status_code}
    if scenario=='recovery':
        result=response.get('result',{}) if isinstance(response,dict) else {}
        parts=result.get('status',{}).get('message',{}).get('parts',[])
        text=' '.join(str(x.get('text','')) for x in parts if x.get('kind')=='text')
        out.update(reply=text,checkout_present='checkout_jwt' in str(result),safe_guidance='다시 송금하지' in text and '실패 항목명' in text)
    else:out['response']=response
    return out

def run(args,kit):
    scenario=args.get('scenario','eggs')
    if scenario not in QUERIES or kit.shop_url.rstrip('/')!=HOST:return {'error':'시나리오 또는 현재 주소 불일치'}
    with httpx.Client(timeout=10,follow_redirects=False) as client:return check(client,scenario)