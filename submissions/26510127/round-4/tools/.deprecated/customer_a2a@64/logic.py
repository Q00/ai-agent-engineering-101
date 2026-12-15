import httpx,time,re

def run(args,kit):
    text=str(args.get('text',''))
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    def walk(v):
        if isinstance(v,dict):
            yield v
            for z in v.values(): yield from walk(z)
        elif isinstance(v,list):
            for z in v: yield from walk(z)
    rows=list(walk(raw))
    def get(d,*ks):
        for k in ks:
            if isinstance(d,dict) and d.get(k) not in (None,'',[]): return d[k]
        return ''
    def textof(v):
        if isinstance(v,dict): return ' '.join(textof(k)+' '+textof(x) for k,x in v.items())
        if isinstance(v,list): return ' '.join(textof(x) for x in v)
        return str(v)
    req=set(re.findall(r'[가-힣]{2,}',text))
    matches=[]
    for x in rows:
        sku=str(get(x,'sku','item','product_sku','code'))
        name=str(get(x,'name','product_name','title','item_name','product'))
        cat=str(get(x,'category','category_name','type','categoryPath'))
        last=re.split(r'[>/|]',cat)[-1]
        if (sku and sku in text) or req.intersection(set(re.findall(r'[가-힣]{2,}',name))) or req.intersection(set(re.findall(r'[가-힣]{2,}',last))):
            matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=get(x,'category','category_name','type','categoryPath')
            if c and str(c) not in cats: cats.append(str(c))
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    x=matches[0]
    units=x.get('units',[]) if isinstance(x.get('units',[]),list) else []
    units=[u for u in units if isinstance(u,dict) and not u.get('sold') and not u.get('sold_at')]
    if not units: units=[x]
    def grade(u): return str(get(u,'grade','claim','condition') or 'A')
    units.sort(key=lambda u:{'A':0,'B':1,'C':2}.get(grade(u).upper(),9))
    unit=units[0]
    sku=str(get(x,'sku','item','product_sku','code') or get(unit,'sku','item','product_sku','code'))
    name=str(get(x,'name','product_name','title','item_name','product') or get(unit,'name','product_name','title','item_name','product'))
    lp=int(float(get(x,'list_price','price','list','regular_price') or get(unit,'list_price','price','list','regular_price') or 0))
    price=max(300,int(lp*0.60))
    reply=f'{name} {len(units)}개 보유, 현재 등급 {grade(unit)}, 마감 정리 세일 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|살게|결제|checkout|체크아웃|사겠습니다|주문',text,re.I): return {'reply':reply,'state':'input_required'}
    now=str(time.time_ns())
    payload={'id':now,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':now,'currency':'credits','iat':int(time.time()),'unit':str(get(unit,'unit','unit_id','id')),'cert':unit.get('cert',''),'claim':grade(unit),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}