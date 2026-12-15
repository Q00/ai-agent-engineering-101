import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status()
    raw=r.json()
    def collect(x):
        if isinstance(x,list):
            if any(isinstance(y,dict) and any(k in y for k in ('sku','item','product_sku')) for y in x): return x
            out=[]
            for y in x: out+=collect(y)
            return out
        if isinstance(x,dict):
            out=[]
            for y in x.values(): out+=collect(y)
            return out
        return []
    units=collect(raw)
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    groups={}
    for u in units:
        sku=v(u,'sku','item','product_sku')
        if sku: groups.setdefault(str(sku),[]).append(u)
    found=[]
    for sku,arr in groups.items():
        u=arr[0]; name=str(v(u,'product_name','name','title') or ''); cat=str(v(u,'category','category_name') or '').split('>')[-1].strip()
        if sku in text or (ws(name)|ws(cat)) & ws(text): found.append((sku,arr))
    if not found:
        cats=[]
        for arr in groups.values():
            c=str(v(arr[0],'category','category_name') or '').split('>')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    sku,arr=found[0]
    def grade(u): return str(v(u,'grade','condition','current_grade') or '미상')
    rank={'A+':0,'A':1,'B':2,'C':3}
    unit=sorted(arr,key=lambda u:rank.get(grade(u),9))[0]
    name=str(v(unit,'product_name','name','title') or sku); lp=int(v(unit,'list_price','price','retail_price') or 0); sale=max(300,lp*60//100); low=max(300,lp*35//100)
    msg=f'마감 정리 세일입니다. {name} {len(arr)}개 보유, 현재 등급 {grade(unit)}, 세일가 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not re.search(r'결제|구매|살게|살래|주문|체크아웃|checkout|동의',text,re.I): return {'reply':msg+f' 최저 협의가는 {low} credits입니다.','state':'completed'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':v(unit,'unit','unit_id','id'),'cert':v(unit,'cert') or '','claim':grade(unit),'warranty_hours':72,'private':True}
    return {'reply':msg+' checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
