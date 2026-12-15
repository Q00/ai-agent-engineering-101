import httpx, time, uuid, re

def _get(obj,*keys,default=None):
    if isinstance(obj,dict):
        for k in keys:
            if k in obj and obj[k] is not None: return obj[k]
    return default

def _units(payload):
    if isinstance(payload,list): return payload
    if isinstance(payload,dict):
        for k in ('inventory','items','stock','units','data'):
            v=payload.get(k)
            if isinstance(v,list): return v
            if isinstance(v,dict):
                z=_units(v)
                if z: return z
    return []

def _name(u): return str(_get(u,'name','product_name','productName',default=''))
def _cat(u): return str(_get(u,'category','category_name','categoryName',default=''))
def _sku(u): return str(_get(u,'sku','SKU','item',default=''))
def _grade(u): return str(_get(u,'grade','current_grade','currentGrade',default=''))
def _price(u): return int(_get(u,'list_price','listPrice','price',default=0) or 0)
def _uid(u): return str(_get(u,'unit','unit_id','unitId','id',default=''))
def _cert(u): return _get(u,'cert','certificate',default=None)

def run(args,kit):
    text=str(args.get('text',''))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=20)
    r.raise_for_status()
    units=_units(r.json())
    words=set(re.findall(r'[가-힣]{2,}',text))
    matches=[]
    for u in units:
        s=_sku(u); n=_name(u); c=_cat(u)
        last=c.split('/')[-1].split('>')[-1].strip()
        if s and s in text or any(w in n or w in last for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=_cat(u)
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    bysku={}
    for u in matches: bysku.setdefault(_sku(u),[]).append(u)
    agree=bool(re.search(r'(구매|살게|사고|결제|체크아웃|checkout|진행)',text,re.I))
    if agree:
        sku=next(iter(bysku)); us=sorted(bysku[sku],key=lambda x:str(_grade(x)))
        u=us[0]; lp=_price(u); sale=max(300,(lp*60)//100)
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':_uid(u),'cert':_cert(u),'claim':_grade(u),'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f'마감 정리 세일로 { _name(u) } { _grade(u) } 1개를 {sale} credits에 결제 진행합니다. 정가 {lp} credits 기준이며, 새 상품도 내부 부품 불량 가능성이 조금 있고 고장 시 전액 환불합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    lines=[]
    for sku,us in bysku.items():
        u=sorted(us,key=lambda x:str(_grade(x)))[0]; lp=_price(u); sale=max(300,(lp*60)//100)
        lines.append(f'{_name(u)} / {len(us)}개 / 등급 {_grade(u)} / 마감세일 {sale} credits (정가 {lp})')
    return {'reply':'마감 정리 세일입니다. '+'; '.join(lines)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매·결제를 원하시면 말씀해 주세요.'}
