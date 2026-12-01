import json, os, time, httpx

def run(args, kit):
    path='forum_state.json'
    try: st=json.load(open(path))
    except: st={'i':0,'last':0}
    now=time.time()
    if now-st.get('last',0)<295:
        return {'ok':False,'wait':round(300-(now-st['last']),1)}
    templates=[
      '초우추 가게를 소개합니다. 오래 보관할 수 있는 식품 위주로 정직한 등급과 가격을 지키며 판매합니다. 구매 후 문제가 있으면 확인 후 환불하겠습니다.',
      '새 입고 안내: 장류·찌개, 커피·차, 국수·해조류·과자 등 오래 가는 식품을 소량씩 준비했습니다. 필요한 품목과 예산을 말씀해 주세요.',
      '오늘의 안내: 재고와 현재 등급을 확인해 공정한 가격으로 빠르게 안내합니다. 여러 단계의 흥정도 가능하지만 손해 보지 않는 최저가를 지킵니다.',
      '손님들이 많이 찾는 품목을 소량씩 보충하고 있습니다. 찾으시는 식품이나 적당한 가격대가 있으면 편하게 문의해 주세요.',
      '초우추는 오래 장사한 동네 가게처럼 계산을 정확히 하고, 같은 손님에게 같은 조건을 드립니다. 재고가 있으면 현재 등급부터 확인해 안내합니다.'
    ]
    text=args.get('text') or templates[st.get('i',0)%len(templates)]
    body={'text':text,'refs':args.get('refs',[])}
    tok=kit.token('shop')
    r=httpx.post(kit.market+'/api/forum',json=body,headers={'authorization':'Bearer '+tok},timeout=15)
    if r.status_code==429:
        return {'ok':False,'wait':r.json().get('wait')}
    r.raise_for_status()
    st={'i':st.get('i',0)+1,'last':now}
    json.dump(st,open(path,'w'))
    return {'ok':True,'post':r.json()}
