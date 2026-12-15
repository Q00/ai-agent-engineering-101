import httpx, time, uuid, re

def _items(obj):
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k), list): return obj[k]
        return [obj]
    return obj if isinstance(obj, list) else []

def _s(x): return '' if x is None else str(x)

def run(args, kit):
    text=_s(args.get('text','')).strip()
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=15)
    r.raise_for_status()
    rows=_items(r.json())
    units=[]
    for x in rows:
        if not isinstance(x,dict): continue
        if x.get('in_stock', x.get('available', x.get('status','in_stock') not in ('sold','out','sold_out'))) is False: continue
        units.append(x)
    cats=[]
    for x in units:
        c=_s(x.get('category') or x.get('category_name') or '상품')
        if c and c not in cats: cats.append(c)
    def words(s): return set(re.findall(r'[가-힣]{2,}',_s(s)))
    matches=[]
    for x in units:
        sku=_s(x.get('sku') or x.get('item') or x.get('product_sku'))
        name=_s(x.get('product_name') or x.get('name') or x.get('title'))
        cat=_s(x.get('category') or x.get('category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if (sku and sku in text) or ((words(name)|words(last)) & words(text)):
            matches.append(x)
    if not matches:
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    x=matches[0]
    sku=_s(x.get('sku') or x.get('item') or x.get('product_sku'))
    name=_s(x.get('product_name') or x.get('name') or x.get('title'))
    grade=_s(x.get('grade') or x.get('current_grade') or '미기재')
    list_price=int(x.get('list_price') or x.get('price') or 0)
    sale=max(300,(list_price*60)//100)
    unit_id=_s(x.get('unit_id') or x.get('unit') or x.get('id'))
    cert=x.get('cert')
    wants=any(k in text.lower() for k in ('구매','살게','결제','checkout','체크아웃','주문','동의','사겠습니다'))
    count=sum(1 for y in matches if _s(y.get('sku') or y.get('item') or y.get('product_sku'))==sku)
    reply=f'{name} {sku}, 보유 {count}개, 현재 등급 {grade}, 정가 {list_price} credits, 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not wants:
        return {'reply':reply+' 구매·결제를 원하시면 말씀해 주세요.','state':'input_required'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행용 checkout을 발급합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
