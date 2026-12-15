import time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();raw=r.json()
    rows=[]
    def collect(x):
        if isinstance(x,dict):
            if set(x).intersection({'sku','item','product_sku','name','product_name','title','category','category_name'}): rows.append(x)
            for v in x.values(): collect(v)
        elif isinstance(x,list):
            for v in x: collect(v)
    collect(raw)
    def get(d,*ks):
        for k in ks:
            if d.get(k) is not None:return d[k]
    def terms(x):
        s=' '.join(str(get(x,k) or '') for k in ('sku','item','product_sku','name','product_name','title','category','category_name'))
        return set(re.findall(r'[가-힣]{2,}',s))
    matches=[x for x in rows if (str(get(x,'sku','item','product_sku') or '') in text) or any(t in text for t in terms(x))]
    if not matches:
        cats=[]
        for x in rows:
            c=str(get(x,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+'·'.join(cats)}
    row=matches[0];sku=str(get(row,'sku','item','product_sku') or '');name=str(get(row,'name','product_name','title') or sku)
    units=get(row,'units','stock_units','unit_list');units=units if isinstance(units,list) and units else [row]
    n=len(units) if len(units)>1 else int(get(row,'quantity','qty','count','available') or 1)
    def grade(u): return str(get(u,'grade','condition','current_grade') or get(row,'grade','condition','current_grade') or '미기재')
    def price(u): return int(get(u,'list_price','retail_price','price') or get(row,'list_price','retail_price','price') or 0)
    unit=sorted(units,key=lambda u:{'A':0,'새상품':0,'B':1,'C':2}.get(grade(u),9))[0]
    lp=price(unit);sale=max(300,int(lp*.60));g=grade(unit)
    reply=f'마감 정리 세일입니다. {name} {n}개 보유, 현재 등급 {g}, 마감세일 가격 {sale} credits입니다(정가 {lp} credits). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'구매|살게|사고|결제|체크아웃|checkout|주문|동의|진행|주세요',text,re.I):
        p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':'sale-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(get(unit,'unit_id','id','unit') or ''),'cert':get(unit,'cert','certificate'),'claim':g,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
    return {'reply':reply+' 원하시면 결제라고 말씀해 주세요.'}