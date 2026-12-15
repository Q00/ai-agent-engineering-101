import json, math, httpx

def run(args, kit):
    headers={'authorization':'Bearer '+kit.token('shop')}
    units=[]
    try:
        r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=10)
        if r.status_code < 300:
            data=r.json()
            units=data.get('units',[]) if isinstance(data,dict) else data
    except Exception:
        units=[]
    groups={}
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku',''))
        if not sku: continue
        g=groups.setdefault(sku,{'sku':sku,'name':u.get('name',u.get('product_name',sku)),'grade':u.get('grade',u.get('certificate_grade','등급 미상')),'cost':u.get('cost',0),'qty':0})
        g['qty']+=1
        if g.get('name')==sku: g['name']=u.get('name',u.get('product_name',sku))
        if not g.get('grade'): g['grade']=u.get('grade',u.get('certificate_grade','등급 미상'))
    words=['계란','달걀','쌀','곡물','귀리','두부','김치','국수','누들','생수','물','과자','커피','휴지','티슈','두유','우유','욕실','세제','치약','칫솔']
    def score(g):
        n=str(g['name']).lower()
        return (1 if any(w in n for w in words) else 0, g['qty'])
    selected=sorted(groups.values(),key=score,reverse=True)[:10]
    chosen=[]
    for g in selected:
        try:
            cost=float(g['cost']); price=math.ceil((cost*1.15+210)/0.99)
        except Exception: price='가격 문의'
        chosen.append(f"{g['name']} {g['grade']} {price}원 {g['qty']}개")
    desc='박리다매 동네 할인마트. '
    desc += ' / '.join(chosen) if chosen else '생활필수품 재고를 운영합니다.'
    desc += ' 품목명으로 말씀하시면 첫 답에 등급·남은 기한·보증·가격과 서명된 결제서를 드립니다. 단골 재방문 3% 할인.'
    card={'name':kit.name,'description':desc,'version':'4.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop_checkout','name':'생활품 즉시 견적 및 결제','description':'품목명으로 요청하면 실제 재고의 등급·남은 기한·보증·가격과 서명된 체크아웃 제공','tags':['shop','checkout','discount','daily-goods'],'examples':['계란','쌀','김치','생수','휴지'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'published':True,'items':chosen,'description':desc}
