import json,time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    rows=inv.get('inventory',inv if isinstance(inv,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',rows.get('units',[]))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    def toks(s):
        return set(re.findall(r'[가-힣]{2,}',str(s)))
    matches=[]
    for u in rows:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'name','product_name','product'))
        cat=str(val(u,'category','category_name'))
        if sku and sku in text or toks(name)|toks(cat[-20:]) & toks(text): matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    u0=matches[0]
    sku=str(val(u0,'sku','item','product_sku'))
    same=[u for u in rows if str(val(u,'sku','item','product_sku'))==sku]
    def grade(u): return str(val(u,'grade','claim','condition'))
    rank={'S':0,'A':1,'B':2,'C':3}
    unit=sorted(same,key=lambda u:rank.get(grade(u).upper(),9))[0]
    name=str(val(unit,'name','product_name','product'))
    grade0=grade(unit)
    lp=int(val(unit,'list_price','price','list') or 0)
    sale=max(300,int(lp*.60))
    low=max(300,int(lp*.35))
    agree=any(x in text.lower() for x in ['결제','구매','살게','구매할게','checkout','동의','진행'])
    reply=f'마감 정리 세일입니다! {name} {len(same)}개, 현재 등급 {grade0}, 마감세일 가격 {sale} credits(정가 {lp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree:return {'reply':reply+' 구매·결제 진행을 말씀해 주시면 1개 checkout을 발급합니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit_id','id','unit'),'cert':val(unit,'cert'),'claim':grade0,'warranty_hours':72,'private':True}
    return {'reply':reply+' checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
