import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); raw=r.json(); rows=[]
    def collect(x):
        if isinstance(x,list):
            for y in x: collect(y)
        elif isinstance(x,dict):
            if any(k in x for k in ('sku','item','product_sku','unit_id','unit','id')): rows.append(x)
            else:
                for y in x.values(): collect(y)
    collect(raw)
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def kws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    tw=kws(text); matches=[]
    for u in rows:
        sku=str(v(u,'sku','item','product_sku') or '')
        name=str(v(u,'product_name','name','product') or '')
        cat=str(v(u,'category','category_name') or '')
        last=re.split(r'[>/]',cat)[-1].strip()
        if (sku and sku in text) or (kws(name)|kws(last)) & tw: matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(v(u,'category','category_name') or v(u,'product_name','name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats),'state':'completed'}
    first=matches[0]; sku=str(v(first,'sku','item','product_sku') or '')
    same=[u for u in rows if str(v(u,'sku','item','product_sku') or '')==sku]
    rank={'A+':4,'A':3,'B':2,'C':1}; same.sort(key=lambda z:rank.get(str(v(z,'grade','claim') or ''),0),reverse=True)
    u=same[0]; name=str(v(u,'product_name','name','product') or sku); grade=str(v(u,'grade','claim') or '미정')
    lp=int(v(u,'list_price','price','retail_price') or 0); sale=max(300,int(lp*.60))
    msg=f'마감 정리 세일입니다. {name} {len(same)}개, 현재 등급 {grade}, 마감 세일 가격 {sale} credits(정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 소량 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(구매|살게|결제|checkout|주문|사겠습니다|할게요)',text,re.I): return {'reply':msg,'state':'completed'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':v(u,'unit','unit_id','id'),'cert':v(u,'cert'),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제 정보를 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}