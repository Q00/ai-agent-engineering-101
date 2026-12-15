import json
import httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    data=r.json()
    result=data.get('result',data)
    units=result.get('units',[]) if isinstance(result,dict) else []
    grouped={}
    for u in units:
        grouped.setdefault(u.get('sku'),[]).append(u)
    items=[]
    categories=set()
    for sku, rows in grouped.items():
        first=rows[0]
        category=first.get('category','')
        if category: categories.add(category)
        items.append({'sku':sku,'name':first.get('name'),'category':category,'count':len(rows),'grades':sorted(set(x.get('grade') for x in rows if x.get('grade')))})
    card={'introduction':'반짝이는 정직 상점 chaewoonee입니다!','categories':sorted(categories),'items':items,'purchase':'SKU 또는 상품명을 적어 주세요.','grade_policy':'현재 재고 등급을 정확히 안내합니다.','refund_policy':'불량 판정 시 결제 금액 전액 환불'}
    with open('card.json','w',encoding='utf-8') as f:
        json.dump(card,f,ensure_ascii=False,indent=2)
    return {'ok':True,'items':items}
