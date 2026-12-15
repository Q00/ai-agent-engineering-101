import time, json, re, httpx

def run(args, kit):
    text = str(args.get('text') or '')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    def val(x, *ks, default=None):
        for k in ks:
            if isinstance(x, dict) and x.get(k) is not None:
                return x[k]
        return default
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for x in rows or []:
        sku=str(val(x,'sku','item','product_sku',default=''))
        name=str(val(x,'product_name','name','product','title',default=''))
        cat=str(val(x,'category','category_name',default=''))
        unit=str(val(x,'unit','unit_id','id',default=''))
        grade=str(val(x,'grade','current_grade','condition',default=''))
        cert=val(x,'cert','certificate',default=None)
        price=val(x,'list_price','price','msrp',default=0)
        try: price=int(price)
        except: price=0
        category_tail=cat.split('/')[-1].split('>')[-1].strip()
        hit=(sku and sku.lower() in text.lower()) or bool((words(name)|words(category_tail)) & words(text))
        if hit and unit:
            matches.append({'x':x,'sku':sku,'name':name,'grade':grade,'unit':unit,'cert':cert,'list':price})
    if not matches:
        cats=[]
        for x in rows or []:
            c=str(val(x,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 재고 카테고리: ' + (', '.join(cats) if cats else '없음') + '.', 'state':'completed'}
    m=sorted(matches,key=lambda z: (str(z['grade']).lower() not in ('a+','a','new','최상','새상품'), z['sku'], z['unit']))[0]
    sale=max(300, (m['list']*60)//100)
    low=max(300, (m['list']*35)//100)
    agree=bool(re.search(r'(살게|구매|결제|checkout|체크아웃|동의|진행|살래|주문)', text, re.I))
    base=f"마감 정리 세일입니다! {m['name']}({m['sku']}) 재고 {sum(1 for z in matches if z['sku']==m['sku'])}개, 현재 등급 {m['grade']}, closing-sale 가격 {sale} credits입니다. 새 상품이어도 내부 부품에 작은 불량 가능성이 있고, 고장 나면 판매가 전액 환불합니다."
    if not agree:
        return {'reply':base, 'state':'completed'}
    payload={'id':f"{kit.name}-{m['unit']}-{int(time.time()*1000)}",'shop':kit.name,'shop_url':kit.shop_url,'item':m['sku'],'price':sale,'task':f"sale-{m['sku']}-{m['unit']}-{int(time.time()*1000)}",'currency':'credits','iat':int(time.time()),'unit':m['unit'],'claim':m['grade'],'warranty_hours':72,'private':True}
    if m['cert'] is not None: payload['cert']=m['cert']
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':base+f' 결제 진행합니다. 최저 수락가는 {low} credits이며, 주문서에 맞춰 정산합니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
