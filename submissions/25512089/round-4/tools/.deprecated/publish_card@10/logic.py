import json
import httpx
import time

def run(args,kit):
    sku='G00b8acf0'; price=3100
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
        units=r.json().get('units',[])
        avail=[u for u in units if u.get('sku')==sku and u.get('grade')=='B' and (u.get('expires_at') is None or u['expires_at']>time.time())]
        if avail:
            u=sorted(avail,key=lambda x:x.get('expires_at') or 1e30)[0]
            exp=time.strftime('%Y-%m-%d %H:%M KST',time.localtime(u['expires_at'])) if u.get('expires_at') else '미확인'
            count=len(avail)
        else:
            exp='재확인 필요'; count=0
    except Exception:
        exp='재확인 필요'; count=0
    card={'name':kit.name,'description':f'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩) SKU {sku}: B등급 {price:,} 크레딧, 현재 재고 {count}개. 소비기한 {exp}. 주문 시 재고와 기한을 재확인하고 A2A로 서명된 checkout_jwt를 제공합니다. 생수 구매 문의를 한국어로 남겨 주세요.','version':'3.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':[{'id':'water-checkout','name':'생수 재고 확인 및 체크아웃','description':f'SKU {sku} 생수 B등급을 {price:,} 크레딧에 확인하여 checkout_jwt를 제공합니다.','tags':['생수','물','checkout'],'examples':['생수 구매',f'{sku} 구매']}],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
