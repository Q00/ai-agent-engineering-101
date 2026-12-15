import httpx, re, time, uuid

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=20)
    r.raise_for_status()
    body = r.json()
    inv = body.get('inventory', body.get('items', body if isinstance(body,list) else []))
    if isinstance(inv, dict): inv = inv.get('items', [])
    units = [x for x in inv if isinstance(x,dict) and not x.get('sold') and not x.get('sold_at') and not x.get('removed')]
    def val(x,*ks):
        for k in ks:
            if x.get(k) is not None: return x[k]
        return ''
    def lastcat(x):
        c=str(val(x,'category','category_name'))
        return re.split(r'[>/|,\\s]+',c)[-1]
    def words(x):
        s=str(val(x,'name','product_name'))+' '+lastcat(x)
        return set(re.findall(r'[가-힣]{2,}',s))
    matches=[]
    for x in units:
        sku=str(val(x,'sku','item','product_sku'))
        if sku and sku in text or any(w in text for w in words(x)):
            matches.append(x)
    agree=bool(re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|주문|동의|진행)',text,re.I))
    if not matches:
        cats=[]
        for x in units:
            c=str(val(x,'category','category_name'))
            if c and c not in cats: cats.append(c)
        reply='현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')
        return {'reply':reply,'state':'completed'}
    x=matches[0]
    sku=str(val(x,'sku','item','product_sku'))
    same=[u for u in units if str(val(u,'sku','item','product_sku'))==sku]
    def grade(u): return str(val(u,'grade','claim','condition') or '미기재')
    rank={'new':0,'새상품':0,'a':1,'A':1,'b':2,'B':2,'c':3,'C':3}
    u=sorted(same,key=lambda z:rank.get(grade(z),9))[0]
    listp=int(val(u,'list_price','listPrice','price','unit_price') or 0)
    price=max(300,(listp*60)//100)
    name=str(val(u,'name','product_name') or sku)
    reply=f'마감 정리 세일입니다. {name} {len(same)}개 보유, 현재 등급 {grade(u)}, 마감가 {price} credits입니다(정가 {listp} credits 근거). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agree:
        unit_id=val(u,'unit','unit_id','id')
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':u.get('cert',''),'claim':grade(u),'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제를 진행하시면 됩니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}