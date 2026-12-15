import httpx, time, re, uuid

def _words(s): return set(re.findall(r'[가-힣]{2,}', s or ''))
def _items(obj):
    if isinstance(obj,list): return obj
    if isinstance(obj,dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k),list): return obj[k]
    return []
def _v(x,*ks,default=None):
    for k in ks:
        if isinstance(x,dict) and x.get(k) is not None:return x[k]
    return default

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status()
    inv=_items(r.json()); req=_words(text); matches=[]
    for u in inv:
        sku=str(_v(u,'sku','item','product_sku',default='')); name=str(_v(u,'product_name','name','title',default='')); cat=str(_v(u,'category','category_name',default='')); last=cat.split('>')[-1].split('/')[-1].strip()
        if (sku and sku in text) or req.intersection(_words(name+' '+last)): matches.append(u)
    if not matches:
        cats=[]
        for u in inv:
            c=str(_v(u,'category','category_name',default=''))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    grouped={}
    for u in matches: grouped.setdefault(str(_v(u,'sku','item','product_sku',default='')),[]).append(u)
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|체크아웃|checkout|동의|진행)',text,re.I)); om=re.search(r'(?:가격|금액|credits?|크레딧)\s*[:=]?\s*(\d+)',text,re.I); offer=int(om.group(1)) if om else None
    lines=[]
    for sku,us in grouped.items():
        u=sorted(us,key=lambda z:str(_v(z,'grade','claim',default='')))[0]; name=str(_v(u,'product_name','name','title',default=sku)); grade=str(_v(u,'grade','claim','current_grade',default='')); lp=int(_v(u,'list_price','price','listPrice',default=0)); sale=max(300,int(lp*.60));
        lines.append(f'{name} {len(us)}개, 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if agree:
            if offer is not None:sale=max(300,min(sale,offer))
            p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(sale),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':_v(u,'unit_id','unit','id'),'cert':_v(u,'cert',default=None),'claim':grade,'warranty_hours':72,'private':True}
            return {'reply':'\n'.join(lines)+'\ncheckout을 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
    return {'reply':'\n'.join(lines)+'\n구매·결제 동의 시 checkout을 진행합니다.'}
