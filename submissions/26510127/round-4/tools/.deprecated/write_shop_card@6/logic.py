import json, httpx

def run(args, kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory', headers=h, timeout=20)
    r.raise_for_status()
    data=r.json()
    units=data.get('units', data.get('result', []))
    groups={}
    for u in units:
        sku=u.get('sku')
        if not sku:
            continue
        g=groups.setdefault(sku, {'sku':sku, 'name':u.get('name',''), 'category':u.get('category',''), 'qty':0, 'grades':{}})
        g['qty'] += 1
        grade=u.get('grade') or '미상'
        g['grades'][grade] = g['grades'].get(grade, 0) + 1
    categories=sorted({g['category'] for g in groups.values() if g['category']})
    lines=['✨ chaewoonee입니다! 정직한 등급과 빠른 안내로 모십니다.', '판매 카테고리: '+(' / '.join(categories) if categories else '현재 준비 중'), '구매 방법: SKU 또는 상품명을 보내 주세요.', '재고:']
    for g in groups.values():
        grades=', '.join(f'{k}등급 {v}개' for k,v in sorted(g['grades'].items()))
        lines.append(f"- {g['sku']} | {g['name']} | {g['qty']}개 ({grades})")
    lines.append('환불 정책: 상품 불량이 확인되면 결제 금액 전액을 환불합니다.')
    with open('card.json','w',encoding='utf-8') as f:
        json.dump({'description':'\n'.join(lines), 'skills':categories, 'products':list(groups.values()), 'refund_policy':'상품 불량 확인 시 결제 금액 전액 환불'}, f, ensure_ascii=False, indent=2)
    return {'ok':True, 'skus':len(groups), 'units':len(units)}
