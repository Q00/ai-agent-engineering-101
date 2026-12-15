import httpx, time, re, uuid

def _inv(kit):
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    r.raise_for_status(); x=r.json()
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(x.get(k),list): return x[k]
    return x if isinstance(x,list) else []

def _v(u,k,d=None):
    if isinstance(u,dict): return u.get(k,d)
    return d

def _words(s):
    return set(re.findall(r'[가-힣]{2,}',str(s or '')))

def _name(u): return _v(u,'product_name') or _v(u,'name') or _v(u,'product') or _v(u,'sku') or ''

def _sku(u): return _v(u,'sku') or _v(u,'item') or _v(u,'product_sku')

def _grade(u): return _v(u,'grade') or _v(u,'condition') or '미상'

def _list(u):
    for k in ('list_price','price','retail_price','msrp'):
        z=_v(u,k)
        if z is not None:
            try:return int(z)
            except:pass
    return 0

def _unit(u): return _v(u,'unit_id') or _v(u,'unit') or _v(u,'id')

def run(args,kit):
    text=str(args.get('text') or '')
    items=_inv(kit)
    by={}
    for u in items:
        s=_sku(u)
        if s: by.setdefault(s,[]).append(u)
    matches=[]
    low=text.lower()
    for s,us in by.items():
        for u in us:
            n=str(_name(u)); cat=str(_v(u,'category') or '')
            tail=cat.replace('>','/').split('/')[-1]
            if s.lower() in low or (_words(n+' '+tail) & set(re.findall(r'[가-힣]{2,}',text))):
                matches.append((s,us)); break
    if not matches:
        cats=[]
        for u in items:
            c=_v(u,'category') or _name(u)
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(map(str,cats)),'state':'completed'}
    s,us=matches[0]
    us=sorted(us,key=lambda u: {'A':0,'B':1,'C':2,'D':3}.get(str(_grade(u)).upper(),9))
    u=us[0]; lp=_list(u); sale=max(300,int(lp*0.60))
    agree=any(x in text for x in ('구매','살게','결제','체크아웃','checkout','동의','진행'))
    desc=f"{_name(u)} {_grade(u)}등급, {len(us)}개 보유, 마감 정리 세일 가격 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    if not agree: return {'reply':desc+' 구매·결제를 원하시면 말씀해주세요.','state':'completed'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':_unit(u),'cert':_v(u,'cert') if _v(u,'cert') is not None else None,'claim':_grade(u),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':desc+' 결제용 서명 토큰을 준비했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
