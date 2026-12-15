import time, json, re, uuid
import httpx

def _get(obj, *keys, default=None):
    if isinstance(obj, dict):
        for k in keys:
            if k in obj:
                return obj[k]
    return default

def _units(payload):
    if isinstance(payload, dict):
        for k in ('inventory','items','stock','units','data'):
            v=payload.get(k)
            if isinstance(v,list): return v
            if isinstance(v,dict):
                got=_units(v)
                if got: return got
    if isinstance(payload,list): return payload
    return []

def _txt(x):
    return str(x or '')

def _grade(u):
    return _get(u,'grade','current_grade','condition',default='')

def _price(u):
    v=_get(u,'list_price','price','catalog_price','msrp',default=0)
    try: return int(v)
    except: return 0

def _sku(u): return _txt(_get(u,'sku','item','product_sku',default=''))
def _name(u): return _txt(_get(u,'name','product_name','title',default=_sku(u)))
def _cat(u): return _txt(_get(u,'category','category_name','product_category',default=''))
def _uid(u): return _txt(_get(u,'unit','unit_id','id',default=''))
def _sale(p): return max(300, int(p*0.60))
def _rank(g):
    s=_txt(g).lower()
    for i,w in enumerate(('new','a','premium','b','c','d','used','faulty')):
        if w in s: return 100-i
    return 50

def run(args, kit):
    text=_txt(args.get('text'))
    url=kit.market.rstrip('/')+'/api/inventory'
    r=httpx.get(url,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    units=_units(r.json())
    words=set(re.findall(r'[가-힣]{2,}',text))
    ask_checkout=bool(re.search(r'(결제|구매|살게|살게요|주문|checkout|check.?out|동의|진행)',text,re.I))
    matches=[]
    for u in units:
        hay=[_sku(u),_name(u),_cat(u)]
        catparts=re.findall(r'[가-힣]{2,}',_cat(u))
        if _sku(u) and _sku(u) in text or words.intersection(set(re.findall(r'[가-힣]{2,}',_name(u)))) or words.intersection(set(catparts)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=_cat(u) or _name(u)
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats or ['없음']), 'state':'completed'}
    groups={}
    for u in matches: groups.setdefault(_sku(u),[]).append(u)
    lines=[]
    for sku, arr in groups.items():
        best=max(arr,key=lambda u:(_rank(_grade(u)),_uid(u)))
        p=_price(best); sp=_sale(p)
        lines.append(f"{_name(best)} ({sku}) {len(arr)}개, 현재 등급 {_grade(best)}, 마감 정리 세일 {_sale(p)} credits (정가 {p} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.")
    if not ask_checkout:
        return {'reply':'\n'.join(lines),'state':'input_required'}
    best=max(matches,key=lambda u:(_rank(_grade(u)),_uid(u)))
    p=_price(best); sp=_sale(p)
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':_sku(best),'price':sp,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':_uid(best),'cert':_get(best,'cert',default=''),'claim':_grade(best),'warranty_hours':72,'private':True}
    return {'reply':f"{_name(best)} {_uid(best)} 1개 checkout 준비 완료입니다. 마감 정리 세일가 {sp} credits (정가 {p} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
