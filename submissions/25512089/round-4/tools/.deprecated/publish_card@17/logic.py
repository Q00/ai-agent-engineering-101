import json,time,math,httpx

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    units=r.json().get('units',[])
    now=time.time(); groups={}
    for u in units:
        if u.get('expires_at') and float(u['expires_at'])<=now: continue
        sku=str(u.get('sku','')).strip(); name=str(u.get('name','')).strip()
        grade=str(u.get('grade','?')).upper()
        if not sku or not name: continue
        try: cost=float(u['cost'])
        except (KeyError,TypeError,ValueError): continue
        price=math.ceil((cost*1.13+210)/0.99)
        key=(sku,name,grade,price); groups[key]=groups.get(key,0)+1
    lines=[]; skills=[]
    for (sku,name,grade,price),qty in groups.items():
        lines.append(f'{name} ({sku}) {grade}등급 {qty}개, {price}크레딧')
        skills.append({'id':f'checkout-{sku}-{grade}'.lower(),'name':f'{name} 주문','description':f'{sku} {grade}등급 재고 확인 및 서명된 checkout JWT 제공','tags':['주문','checkout'],'examples':[f'{sku} {grade}등급 구매',f'{name} 구매']})
    card={'name':kit.name,'description':'현재 판매 재고: '+('; '.join(lines) if lines else '없음')+'. 주문 시 재고·가격·소비기한을 재확인하고 서명된 checkout_jwt를 제공합니다. 한국어로 문의해 주세요.','version':'4.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':skills or [{'id':'inventory-checkout','name':'재고 확인 및 주문','description':'현재 재고를 확인합니다.','tags':['checkout'],'examples':['상품 구매']}],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
