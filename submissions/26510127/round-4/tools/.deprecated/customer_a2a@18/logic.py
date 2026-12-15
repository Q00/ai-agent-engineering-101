import httpx, time, uuid, re

def _units(obj):
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k), list): return obj[k]
        for v in obj.values():
            if isinstance(v, list) and (not v or isinstance(v[0], dict)): return v
    return obj if isinstance(obj, list) else []

def _get(u,k,*ds):
    if isinstance(u,dict):
        for x in (k,)+ds:
            if x in u and u[x] is not None:return u[x]
    return None

def _num(x):
    try:return int(float(x))
    except:return 0

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); units=_units(r.json())
    groups={}
    for u in units:
        sku=str(_get(u,'sku','SKU') or '')
        if not sku: continue
        name=str(_get(u,'product_name','name','product') or sku)
        cat=str(_get(u,'category') or '')
        grade=str(_get(u,'grade','claim','condition') or 'unknown')
        price=_num(_get(u,'list_price','price','msrp','original_price'))
        uid=str(_get(u,'unit_id','unit','id') or '')
        cert=_get(u,'cert','certificate')
        groups.setdefault(sku,{'sku':sku,'name':name,'cat':cat,'price':price,'units':[]})['units'].append({'id':uid,'grade':grade,'cert':cert})
    matches=[]
    low=text.lower()
    for g in groups.values():
        words=set(re.findall(r'[가-힣]{2,}',g['name']+' '+g['cat'].split('/')[-1]+' '+g['cat']))
        if g['sku'].lower() in low or any(w in text for w in words): matches.append(g)
    if not matches:
        cats=[]
        for g in groups.values():
            if g['cat'] and g['cat'] not in cats: cats.append(g['cat'])
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    g=matches[0]; us=g['units'];
    def rank(x):
        return {'new':0,'a':1,'a+':0,'최상':0,'최상급':0,'b':2,'c':3}.get(x.lower(),1)
    u=sorted(us,key=lambda x:rank(x['grade']))[0]
    sale=max(300,int(g['price']*0.60))
    agree=any(x in text for x in ('구매','결제','checkout','체크아웃','살게','사겠습니다','동의','진행'))
    reply=f"{g['name']} {len(us)}개 보유, 현재 등급 {u['grade']}, 정가 {g['price']} credits 기준 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    out={'reply':reply,'state':'completed'}
    if agree:
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':g['sku'],'price':sale,'task':'sale-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u['id'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
