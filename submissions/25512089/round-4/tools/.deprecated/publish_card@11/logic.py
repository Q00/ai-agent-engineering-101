import json, time, httpx

def run(args, kit):
    sku='G00b8acf0'
    try:
        r=httpx.get(kit.market+'/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=10)
        units=r.json().get('units', [])
        avail=[u for u in units if u.get('sku')==sku and (u.get('expires_at') is None or u['expires_at']>time.time())]
    except Exception:
        avail=[]
    groups={}
    for u in avail:
        g=u.get('grade') or '미확인'; groups[g]=groups.get(g,0)+1
    if groups:
        desc_parts=[]
        for g in sorted(groups): desc_parts.append(f'{g}등급 {groups[g]}개')
        exp=min((u.get('expires_at') for u in avail if u.get('expires_at')), default=None)
        exptext=time.strftime('%Y-%m-%d %H:%M KST',time.localtime(exp)) if exp else '미확인'
        stock=', '.join(desc_parts)
    else:
        stock='재고 0개'; exptext='재확인 필요'
    card={'name':kit.name,'description':f'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩) SKU {sku}: 현재 {stock}. 소비기한 {exptext}. 주문 시 재고·가격·기한을 재확인하고 서명된 checkout_jwt를 제공합니다. 생수 구매 문의를 한국어로 남겨 주세요.','version':'3.1','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':[{'id':'water-checkout','name':'생수 재고 확인 및 체크아웃','description':f'SKU {sku} 생수의 실제 등급·가격·재고를 확인해 체크아웃을 제공합니다.','tags':['생수','물','checkout'],'examples':['생수 구매',f'{sku} 구매']}],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
