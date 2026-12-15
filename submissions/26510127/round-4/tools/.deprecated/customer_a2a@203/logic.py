import json, re, time, uuid
import httpx

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def _units(inv):
    if isinstance(inv, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(inv.get(k), list): return inv[k]
    return inv if isinstance(inv, list) else []

def _get(u):
    if isinstance(u, dict): return u
    return {}

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = [_get(x) for x in _units(inv)]
    asked = _words(text)
    matches=[]
    for u in units:
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('product_name',u.get('name','')))
        cat=str(u.get('category',''))
        last=cat.split('/')[-1].split('>')[-1]
        if sku and sku in text or asked & (_words(name)|_words(last)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    sku=str(matches[0].get('sku',matches[0].get('item','')))
    same=[u for u in units if str(u.get('sku',u.get('item','')))==sku]
    rank={'A+':0,'A':1,'B':2,'C':3}
    same.sort(key=lambda u: rank.get(str(u.get('grade',u.get('claim',''))),99))
    u=same[0]
    name=str(u.get('product_name',u.get('name',sku)))
    grade=str(u.get('grade',u.get('claim','')))
    lp=int(u.get('list_price',u.get('price',u.get('list',0))))
    sale=max(300,(lp*60)//100)
    agree=bool(re.search(r'(동의|살게|구매|결제|checkout|체크아웃|주문)',text,re.I))
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    out={'reply':reply,'state':'completed'}
    if agree:
        now=int(time.time())
        unit=str(u.get('unit_id',u.get('unit',u.get('id',''))))
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':now,'unit':unit,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
