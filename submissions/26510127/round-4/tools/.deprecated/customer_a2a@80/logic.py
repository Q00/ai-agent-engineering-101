import httpx, time, uuid

def _s(v): return '' if v is None else str(v)
def _units(obj):
    if isinstance(obj,list): return obj
    if isinstance(obj,dict):
        for k in ('inventory','items','units','stock'):
            if isinstance(obj.get(k),list): return obj[k]
    return []
def _get(u,k,*alts):
    if not isinstance(u,dict): return None
    for x in (k,)+alts:
        if u.get(x) is not None: return u[x]
    return None
def run(args,kit):
    text=_s(args.get('text'))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); units=_units(r.json()); grouped={}
    for u in units:
        sku=_get(u,'sku','item','product_sku')
        if sku: grouped.setdefault(str(sku),[]).append(u)
    words=[w for w in text.split() if len(w)>=2]
    matches=[]
    for sku,us in grouped.items():
        best=sorted(us,key=lambda x:{'A':0,'B':1,'C':2}.get(_s(_get(x,'grade','current_grade')),9))[0]
        name=_s(_get(best,'product_name','name','product')); cat=_s(_get(best,'category','category_name'))
        last=cat.replace('>','/').split('/')[-1].strip()
        if sku in text or any(w in name or w in last for w in words): matches.append((sku,us,best,name))
    if not matches:
        cats=sorted(set(_s(_get(u,'category','category_name')) for u in units if _get(u,'category','category_name')))
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,us,u,name=matches[0]; lp=int(_get(u,'list_price','price','retail_price') or 0); sale=max(300,(lp*60)//100); grade=_s(_get(u,'grade','current_grade'))
    reply=f'마감 정리 세일입니다! {name} ({sku}) {len(us)}개 보유, 현재 등급 {grade}, 정가 {lp} credits 기준 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ('구매','살게','checkout','체크아웃','결제','동의','구입'))
    if not agree: return {'reply':reply+' 구매하시면 체크아웃을 발급해 드릴게요.'}
    unit_id=_get(u,'unit_id','id','unit'); cert=_get(u,'cert')
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':cert if cert is not None else '','claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}