import base64, json, re, time, uuid
import httpx

def _j(x):
    if isinstance(x, dict): return x
    try: return json.loads(x)
    except Exception: return {}

def _units(payload):
    if isinstance(payload, list): return payload
    if not isinstance(payload, dict): return []
    for k in ('inventory','items','stock','units','data'):
        v=payload.get(k)
        if isinstance(v,list): return v
        if isinstance(v,dict):
            z=_units(v)
            if z:return z
    out=[]
    for sku,v in payload.items():
        if isinstance(v,list): out += [dict(x,sku=sku) if isinstance(x,dict) else {'sku':sku,'unit':x} for x in v]
        elif isinstance(v,dict) and any(k in v for k in ('unit','unit_id','id','name','product_name')):
            out.append(dict(v,sku=sku))
    return out

def _get(u,k,d=None):
    if isinstance(u,dict): return u.get(k,d)
    return d

def _price(u):
    p=_get(u,'list_price',_get(u,'price',_get(u,'listPrice',0)))
    try:return max(300,int(round(float(p)*0.60)))
    except:return 300

def _tokens(s):
    return set(re.findall(r'[가-힣]{2,}',str(s or '')))

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); units=_units(r.json())
    by={}
    for u in units:
        sku=_get(u,'sku',_get(u,'item',''))
        if sku: by.setdefault(str(sku),[]).append(u)
    query=_tokens(text)
    matches=[]
    for sku,us in by.items():
        u=us[0]; name=_get(u,'product_name',_get(u,'name',_get(u,'product','')))
        cat=_get(u,'category','')
        if sku in text or query.intersection(_tokens(name)) or query.intersection(_tokens(str(cat).split('/')[-1])):
            matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in by.values():
            c=str(_get(us[0],'category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    agree=bool(re.search(r'(살게|구매|결제|checkout|체크아웃|진행|동의|주세요|주문)',text,re.I))
    sku,us,name,cat=matches[0]
    def grade(u):
        return {'new':5,'새상품':5,'a':4,'A':4,'b':3,'B':3}.get(str(_get(u,'grade','')).strip(),1)
    u=sorted(us,key=grade,reverse=True)[0]
    price=_price(u); g=_get(u,'grade','')
    reply=f'마감 정리 세일입니다! {name} ({sku}) {len(us)}개 보유, 현재 등급 {g}, 마감 판매가 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':reply,'state':'completed'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':_get(u,'unit_id',_get(u,'unit',_get(u,'id',''))),'cert':_get(u,'cert',''),'claim':g,'warranty_hours':72,'private':True}
    payload['cert']=_get(u,'cert','')
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
