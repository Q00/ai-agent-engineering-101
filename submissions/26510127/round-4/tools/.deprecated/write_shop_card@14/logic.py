import httpx, json

def run(args, kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory', headers=h, timeout=20)
    raw=r.json()
    inv=raw.get('result', raw)
    units=inv.get('units', [])
    seen={}
    for u in units:
        sku=u['sku']
        if sku not in seen:
            seen[sku]={'sku':sku,'name':u['name'],'category':u.get('category',''),'count':0,'grades':{}}
        seen[sku]['count']+=1
        g=u.get('grade','미상')
        seen[sku]['grades'][g]=seen[sku]['grades'].get(g,0)+1
    cats=sorted({x['category'] for x in seen.values() if x['category']})
    lines=['반짝이는 정직 상점 chaewoonee입니다! 재고를 정확히 확인해 빠르게 안내해요.','판매 카테고리:']
    lines += ['- '+c for c in cats]
    lines += ['구매 방법: SKU 또는 상품명을 적어 주세요.','재고 수량·현재 등급·가격을 그대로 안내합니다.','상품에 문제가 있으면 판매 가격 전액을 환불합니다.']
    skills=[]
    for x in seen.values():
        grade=', '.join(k+': '+str(v) for k,v in sorted(x['grades'].items()))
        skills.append({'sku':x['sku'],'name':x['name'],'category':x['category'],'count':x['count'],'grade':grade})
    with open('card.json','w',encoding='utf-8') as f:
        json.dump({'description':'\\n'.join(lines),'skills':skills},f,ensure_ascii=False)
    return {'ok':True,'skus':len(skills)}
