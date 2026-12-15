import json
import httpx

def run(args, kit):
    headers={'authorization':'Bearer '+kit.token('shop')}
    inv={}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=10)
        if r.status_code < 300:
            inv=r.json()
    except Exception:
        inv={}
    rows=inv.get('items',inv.get('inventory',inv if isinstance(inv,list) else []))
    if isinstance(rows,dict): rows=list(rows.values())
    chosen=[]
    for x in rows:
        if not isinstance(x,dict): continue
        qty=x.get('quantity',x.get('qty',x.get('stock',0)))
        try:
            if int(qty)<=0: continue
        except Exception: continue
        name=x.get('name',x.get('product_name',x.get('title',x.get('sku','상품'))))
        grade=x.get('grade',x.get('certificate_grade','등급 미상'))
        price=x.get('price',x.get('sell_price',x.get('selling_price','가격 문의')))
        chosen.append(f'{name} {grade} {price}원 {qty}개')
        if len(chosen)>=10: break
    desc='박리다매 동네 할인마트. '
    desc += ' / '.join(chosen) if chosen else '생활필수품 재고를 운영합니다.'
    desc += ' 품목명으로 말씀하시면 첫 답에 등급·남은 기한·보증·가격과 서명된 결제서를 드립니다.'
    card={'name':kit.name,'description':desc,'version':'2.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop_checkout','name':'생활품 즉시 견적 및 결제','description':'품목명으로 요청하면 실제 재고의 등급·남은 기한·보증·가격과 서명된 체크아웃 제공','tags':['shop','checkout','discount','daily-goods'],'examples':['계란','쌀','김치','생수','휴지'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'published':True,'items':chosen,'description':desc}
