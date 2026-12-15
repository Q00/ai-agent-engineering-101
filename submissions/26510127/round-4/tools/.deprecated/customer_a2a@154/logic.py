import time, uuid, re
import httpx

def run(args, kit):
    text = args.get('text','')
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv if isinstance(inv, list) else [])
    matches=[]
    for u in units:
        if u.get('status') not in (None,'in_stock','available'):
            continue
        name=str(u.get('name') or u.get('product_name') or '')
        sku=str(u.get('sku') or u.get('item') or '')
        cat=str(u.get('category') or '').split('/')[-1]
        words=set(re.findall(r'[가-힣]{2,}', name+' '+cat))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=sorted(set(str(u.get('category') or '').split('/')[-1] for u in units))
        return {'reply':'현재 보유 카테고리: '+'、'.join(cats), 'state':'completed'}
    u=matches[0]
    sku=str(u.get('sku') or u.get('item'))
    name=str(u.get('name') or u.get('product_name') or sku)
    same=[x for x in units if str(x.get('sku') or x.get('item'))==sku]
    grade=str(u.get('grade') or '신품')
    listed=int(u.get('list_price') or u.get('price') or 0)
    sale=max(300, (listed*60)//100)
    reply=f'{name} {len(same)}개 보유, 등급 {grade}, 마감 정리 세일 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agreed=any(k in text.lower() for k in ['구매','결제','checkout','살게','살래','주문'])
    if not agreed:
        return {'reply':reply+' 구매·결제 원하시면 말씀해주세요.', 'state':'completed'}
    unit=sorted(same,key=lambda x: 0 if str(x.get('grade','')).lower() in ('a','new','신품') else 1)[0]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit') or unit.get('unit_id') or unit.get('id'),'cert':unit.get('cert',''),'claim':unit.get('grade') or grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.', 'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}, 'state':'completed'}
