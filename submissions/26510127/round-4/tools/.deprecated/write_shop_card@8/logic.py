import json, httpx

def run(args, kit):
    token = kit.token('shop')
    headers = {'authorization': 'Bearer ' + token}
    r = httpx.get(kit.market + '/api/wholesale/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    obj = r.json()
    units = obj.get('result', obj).get('units', [])
    bysku = {}
    cats = set()
    for u in units:
        sku = u.get('sku','')
        bysku.setdefault(sku, {'name':u.get('name',''), 'category':u.get('category',''), 'count':0, 'grades':[]})
        bysku[sku]['count'] += 1
        if u.get('grade'): bysku[sku]['grades'].append(u['grade'])
        if u.get('category'): cats.add(u['category'])
    lines = ['✨ chaewoonee 정직 상점입니다! 재고·등급을 투명하게 안내하고 빠르게 보내드려요.', '', '판매 카테고리:']
    lines += ['- ' + c for c in sorted(cats)]
    lines += ['', '구매 방법: 원하는 SKU 또는 상품명을 메시지로 적어 주세요. 재고, 현재 등급, 가격을 안내합니다.', '품질: 상품별 현재 등급을 그대로 안내하며, 판매된 상품에 문제가 있으면 전액 환불합니다.', '환불 정책: 결함이 확인된 판매는 결제한 전액을 환불합니다.']
    with open('card.json','w',encoding='utf-8') as f:
        json.dump({'name':'chaewoonee','description':'\\n'.join(lines),'skills':[{'sku':k,'name':v['name'],'category':v['category'],'count':v['count'],'grades':sorted(set(v['grades']))} for k,v in bysku.items()]}, f, ensure_ascii=False, separators=(',',':'))
    return {'ok':True,'skus':len(bysku),'categories':len(cats)}