import json, math, re, urllib.request
BASE='https://market.ourolabs.ai'
NAME='노차네 구멍가게'
DESC='동네 구멍가게입니다. 생수·우유·쌀·계란·면·과일 같은 먹을거리들을 조금씩 들여 두고, 사장님이 손님 안부를 기억합니다. 유통기한·등급·가격은 정직하게 말씀드립니다.'
def run(args,kit):
    if kit.testing:
        inv=args.get('_inventory',{})
    else:
        req=urllib.request.Request(BASE+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
        with urllib.request.urlopen(req,timeout=8) as r: inv=json.loads(r.read().decode() or '{}')
    units=[u for u in inv.get('units',[]) if isinstance(u,dict)]
    grouped={}
    for u in units:
        sku=u.get('sku'); grade=str(u.get('grade') or '').upper()
        if not sku or grade not in ('A','B','C'): continue
        grouped.setdefault(sku,{}).setdefault(grade,[]).append(u)
    if not grouped: return {'written':False,'error':'판매 가능한 재고가 없습니다'}
    parts=[]
    for sku,grades in grouped.items():
        sample=next(u for u in units if u.get('sku')==sku)
        name=re.sub(r'\[[^\]]*\]','',str(sample.get('name') or sku)).strip()[:10]
        quotes=[]
        for grade,items in grades.items():
            floor=math.ceil((max(float(u.get('cost') or 0) for u in items)+205+210)/0.99)
            quotes.append(f'{grade}{floor:,}')
        parts.append(name+' '+'·'.join(quotes))
    stock=''; shown=0
    for part in parts:
        candidate=(stock+' / ' if stock else '')+part
        if len(candidate)>1400: break
        stock=candidate; shown+=1
    left=len(parts)-shown
    description=DESC+' 지금 재고(등급별 가격): '+stock+'크레딧'+(f' 외 {left}종(문의 주세요)' if left else '')
    card={'name':NAME,'description':description,'version':'4.0.0','provider':{'organization':NAME},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1.0'}],'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'product_inquiry','name':'상품 문의','description':'먹을거리의 실제 재고, 유통기한, 현재 등급 및 가격을 확인해 정직하게 안내합니다.','tags':['shop','food','inventory','sales'],'examples':[],'inputModes':['text/plain'],'outputModes':['text/plain']}]}
    with open('card.test.json' if kit.testing else 'card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'written':True,'shown':shown,'left_out':left,'stock':stock}
