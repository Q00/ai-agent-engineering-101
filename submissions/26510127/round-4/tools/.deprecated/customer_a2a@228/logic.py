import time, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    inv = body.get('inventory', body if isinstance(body, list) else [])
    units = inv if isinstance(inv, list) else []
    def val(x,*ks):
        for k in ks:
            if k in x: return x[k]
        return None
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku') or '')
        name=str(val(u,'product_name','name','product') or '')
        cat=str(val(u,'category') or '')
        tail=cat.split('/')[-1].split('>')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}', name+' '+tail))
        if sku and sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category') or '미분류').split('/')[-1].split('>')[-1].strip()
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+'·'.join(cats), 'state':'completed'}
    u=sorted(matches,key=lambda x: str(val(x,'grade','claim','quality') or ''))[0]
    sku=str(val(u,'sku','item','product_sku'))
    same=[x for x in units if str(val(x,'sku','item','product_sku'))==sku]
    name=str(val(u,'product_name','name','product') or sku)
    grade=str(val(u,'grade','claim','quality') or '미기재')
    listp=int(val(u,'list_price','price','msrp') or 0)
    sale=max(300, int(listp*0.60))
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|주문|살래|사겠습니다|동의', text, re.I))
    base=f'{name} {len(same)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':base+' 원하시면 결제 진행하겠습니다.', 'state':'completed'}
    unit=sorted(same,key=lambda x: str(val(x,'grade','claim','quality') or ''))[0]
    uid=str(val(unit,'unit_id','unit','id'))
    cert=val(unit,'cert','certificate')
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':base+' 결제용 체크아웃을 보냅니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
