import time, uuid, re
import httpx


def _units(obj):
    if isinstance(obj, list):
        for x in obj:
            yield from _units(x)
    elif isinstance(obj, dict):
        if any(k in obj for k in ('sku','SKU')) and any(k in obj for k in ('unit_id','unitId','id','unit')):
            yield obj
        else:
            for v in obj.values():
                yield from _units(v)


def _get(u, *keys, default=None):
    for k in keys:
        if isinstance(u, dict) and k in u and u[k] is not None:
            return u[k]
    return default


def _words(s):
    if not s:
        return set()
    return set(re.findall(r'[가-힣]{2,}', str(s)))


def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = list(_units(inv))
    grouped = {}
    for u in units:
        sku = str(_get(u,'sku','SKU',default=''))
        if sku:
            grouped.setdefault(sku, []).append(u)
    requested = _words(text)
    agree = bool(re.search(r'(checkout|결제|구매|살게|살께|사겠습니다|주문|동의|진행)', text, re.I))
    matches = []
    for sku, us in grouped.items():
        first = us[0]
        name = str(_get(first,'product_name','productName','name','title',default=sku))
        category = str(_get(first,'category','category_name','categoryName',default=''))
        lastcat = category.split('>')[-1].split('/')[-1].strip()
        if sku in text or requested.intersection(_words(name) | _words(lastcat)):
            matches.append((sku, us, name, category))
    if not matches:
        cats=[]
        for us in grouped.values():
            c=str(_get(us[0],'category','category_name','categoryName',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    sku, us, name, category = matches[0]
    def grade(u):
        return str(_get(u,'grade','condition','quality',default=''))
    rank={'A':0,'A+':0,'새상품':0,'S':0,'B':1,'C':2}
    us=sorted(us,key=lambda u:rank.get(grade(u),1))
    u=us[0]
    list_price=int(_get(u,'list_price','listPrice','price','retail_price','retailPrice',default=0))
    price=max(300, int(list_price*0.60))
    g=grade(u) or '미기재'
    reply=f'마감 정리 세일입니다! {name} {len(us)}개 보유, 현재 등급 {g}, closing-sale 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agree:
        unit=str(_get(u,'unit_id','unitId','id','unit'))
        cert=_get(u,'cert',default=None)
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':g,'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
