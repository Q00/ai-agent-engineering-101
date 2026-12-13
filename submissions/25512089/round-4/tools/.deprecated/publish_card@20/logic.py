import json,time,math,httpx

def num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except:return None

def run(args,kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    try:
        if kit.testing:
            units=[{'sku':'G00b8acf0','name':'생수','grade':'C','cost':2415,'unit':'u1','cert':'c1','kind':'food','supplied_at':time.time(),'expenses':0}]; rate=.01; fixed=210
        else:
            c=httpx.get(kit.market+'/api/chain',timeout=15); c.raise_for_status(); cj=c.json()
            rate=num(cj.get('seller_fee_rate',cj.get('fee_rate'))); fixed=num(cj.get('seller_fee_fixed',cj.get('fixed_fee')))
            r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); units=r.json().get('units',[])
        if rate is None or fixed is None or rate<0 or rate>=1 or fixed<0:return {'ok':False,'error':'판매 수수료를 검증할 수 없습니다.'}
    except Exception:return {'ok':False,'error':'재고 또는 수수료를 확인할 수 없습니다.'}
    now=time.time(); groups={}
    for u in units:
        cost=num(u.get('cost')); supplied=num(u.get('supplied_at')); exp=num(u.get('expires_at'))
        if cost is None or cost<0 or supplied is None or supplied>now+60 or (exp is not None and (exp<=now or exp<supplied)):continue
        sku=str(u.get('sku','')).strip(); name=str(u.get('name','')).strip(); grade=str(u.get('grade','')).upper()
        if not sku or not name or not grade:continue
        kind=str(u.get('kind') or u.get('category') or '').lower()
        key='expenses' if kind in ('food','식품','perishable') else ('storage_cost' if 'storage_cost' in u else 'storage_fee')
        expense=num(u.get(key));
        if expense is None or expense<0:continue
        age=now-supplied; margin=.10 if age<21600 else (.05 if age<43200 else (.01 if age<86400 else 0))
        if exp is not None and exp-now<=43200:margin=0
        price=math.ceil((cost+expense+cost*margin+fixed)/(1-rate)); net=price-math.floor(price*rate)-fixed-cost-expense
        if net<0:continue
        groups[(sku,name,grade,price)]=groups.get((sku,name,grade,price),0)+1
    lines=[];skills=[];seen=set()
    for (sku,name,grade,price),qty in groups.items():
        lines.append(f'{name} ({sku}) {grade}등급 {qty}개, {price}크레딧'); sid=f'checkout-{sku}-{grade}'.lower()
        if sid not in seen: seen.add(sid); skills.append({'id':sid,'name':f'{name} 주문','description':f'{sku} {grade}등급 주문','tags':['주문','checkout'],'examples':[f'{sku} {grade}등급 구매']})
    card={'name':kit.name,'description':'현재 판매 재고: '+('; '.join(lines) if lines else '없음')+'. 주문 시 재고·가격·소비기한을 재확인합니다. 한국어로 문의해 주세요.','version':'4.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':skills or [{'id':'inventory-checkout','name':'재고 확인 및 주문','description':'현재 재고를 확인합니다.','tags':['checkout'],'examples':['상품 구매']}],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
