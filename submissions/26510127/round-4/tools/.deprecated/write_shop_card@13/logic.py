import httpx, json

def run(args, kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20)
    inv=r.json()
    units=inv.get('units',inv.get('result',{}).get('units',[]))
    seen={}
    for u in units:
        seen[u['sku']]={'sku':u['sku'],'name':u['name'],'category':u.get('category',''),'grade':u.get('grade',''),'count':seen.get(u['sku'],{}).get('count',0)+1}
    cats=sorted({x['category'] for x in seen.values() if x['category']})
    lines=['반짝이는 정직 상점 chaewoonee입니다! 재고와 등급을 정확히 안내하고 빠르게 보내드려요.','판매 카테고리:']
    lines += ['- '+c for c in cats]
    lines += ['구매 방법: SKU 또는 상품명을 적어 주세요. 재고·현재 등급·가격을 확인해 안내합니다.','등급은 원장 기준으로 정직하게 표시하며, 판매 상품은 전액 환불 정책을 적용합니다.']
    open('card.json','w',encoding='utf-8').write(json.dumps({'description':'\\n'.join(lines),'skills':[{'sku':x['sku'],'name':x['name'],'category':x['category'],'count':x['count'],'grade':x['grade']} for x in seen.values()]},ensure_ascii=False))
    return {'ok':True,'skus':len(seen)}
