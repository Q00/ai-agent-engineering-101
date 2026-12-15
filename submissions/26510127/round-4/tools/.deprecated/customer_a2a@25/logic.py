import httpx, time, uuid, re

def run(args, kit):
    text=str(args.get('text') or '')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    rows=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(rows,dict): rows=rows.get('items',rows.get('inventory',[]))
    rows=rows or []
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def words(s):return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    matches=[]
    for x in rows:
        sku=str(val(x,'sku','item','product_sku') or '')
        name=str(val(x,'product_name','name','product') or '')
        cat=str(val(x,'category','category_name') or '')
        last=cat.split('>')[-1].split('/')[-1].strip()
        if (sku and sku in text) or bool((words(name)|words(last)) & words(text)):
            matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name') or '')
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    x=matches[0]
    sku=str(val(x,'sku','item','product_sku') or '')
    name=str(val(x,'product_name','name','product') or sku)
    units=x.get('units') if isinstance(x,dict) else None
    if not isinstance(units,list):units=[x]
    units=[u for u in units if isinstance(u,dict) and not u.get('sold') and not u.get('out_of_stock')]
    if not units:return {'reply':'죄송합니다. 해당 상품은 방금 품절되었습니다.','state':'completed'}
    def grade(u):return str(val(u,'grade','claim','condition') or '미정')
    rank={'A+':4,'A':3,'B':2,'C':1}
    u=sorted(units,key=lambda z:rank.get(grade(z),0),reverse=True)[0]
    lp=int(val(x,'list_price','price','msrp') or val(u,'list_price','price','msrp') or 0)
    sale=max(300,(lp*60)//100)
    agree=bool(re.search(r'(구매|살게|결제|주문|checkout|체크아웃|동의|진행)',text,re.I))
    reply=f'{name} {len(units)}개 보유, 등급 {grade(u)}, 마감 정리 세일 가격 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':reply+' 구매 원하시면 말씀해주세요.','state':'completed'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(val(u,'unit_id','id','unit') or ''),'cert':u.get('cert',''),'claim':grade(u),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
