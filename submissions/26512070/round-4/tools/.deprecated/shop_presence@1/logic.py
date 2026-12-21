import json,time,httpx

def run(args,kit):
    op=args.get('op','inventory')
    if op=='card':
        card={'name':'이야기장부','description':'마을 사람의 필요와 이야기를 한 장씩 기억하는 작은 가게. 현재 확인된 판매 재고는 없습니다. 찾는 물건과 필요한 때를 알려 주세요. 개인적인 이야기는 팔지 않습니다.','version':'1.0.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'story_and_need','name':'이야기와 필요한 물건','description':'찾는 물건과 필요한 때를 이야기해 주세요. 재고가 확인되기 전에는 결제서를 발행하지 않습니다.','tags':['상담','수요'],'examples':['세탁세제를 찾고 있어요.']} ]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
        return {'written':True,'card':card}
    headers={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(base_url=kit.market,timeout=15,headers=headers) as c:
        if op=='inventory':
            r=c.get('/api/inventory')
            try: b=r.json()
            except Exception: b=r.text
            with open('data/inventory.jsonl','a',encoding='utf-8') as f: f.write(json.dumps({'ts':int(time.time()),'status':r.status_code,'body':b},ensure_ascii=False)+'\n')
            return {'status':r.status_code,'body':b}
        if op=='post':
            text=str(args.get('text',''))[:2000]
            r=c.post('/api/forum',json={'text':text,'refs':args.get('refs',[])[:10]})
            try: b=r.json()
            except Exception: b=r.text
            return {'status':r.status_code,'body':b}
    return {'error':'unknown op'}
