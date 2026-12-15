import httpx, time, uuid

def _rows(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(x.get(k),list): return x[k]
        if isinstance(x.get('data'),(dict,list)): return _rows(x['data'])
    return []

def _s(x): return str(x or '')

def run(args,kit):
    msg=_s(args.get('text'))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status()
    rows=_rows(r.json()); words=[w for w in msg.replace('/',' ').replace(',',' ').split() if len(w)>=2]; cats=[]; hits=[]
    for u in rows:
        sku=_s(u.get('sku') or u.get('item') or u.get('product_sku')); name=_s(u.get('product_name') or u.get('name') or u.get('title')); cat=_s(u.get('category') or u.get('category_name')); last=cat.split('>')[-1].split('/')[-1].strip()
        if cat and cat not in cats: cats.append(cat)
        if (sku and sku in msg) or any(w in name or w in last for w in words): hits.append(u)
    if not hits: return {'reply':'현재 보유 카테고리: '+(' · '.join(cats) if cats else '없음')}
    def rank(u): return {'A':0,'B':1,'C':2}.get(_s(u.get('grade') or u.get('claim')).upper(),9)
    u=sorted(hits,key=rank)[0]; sku=_s(u.get('sku') or u.get('item') or u.get('product_sku')); name=_s(u.get('product_name') or u.get('name') or u.get('title')); grade=_s(u.get('grade') or u.get('claim') or '미기재'); unit=_s(u.get('unit_id') or u.get('unit') or u.get('id')); same=[x for x in hits if _s(x.get('sku') or x.get('item') or x.get('product_sku'))==sku]
    lp=int(u.get('list_price') or u.get('price') or u.get('msrp') or 0); price=max(300,int(lp*0.60)); base=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {price} credits입니다(정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not any(k in msg.lower() for k in ('구매','살게','결제','체크아웃','checkout','사고')): return {'reply':base+' 원하시면 결제 진행하겠습니다.'}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':'sale-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}