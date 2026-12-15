import time, uuid, re
import httpx

def run(args, kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=headers,timeout=15)
    r.raise_for_status()
    raw=r.json()
    inv=raw.get('inventory',raw) if isinstance(raw,dict) else raw
    if isinstance(inv,dict):
        units=[]
        for sku,v in inv.items():
            if isinstance(v,list):
                for u in v:
                    q=dict(u) if isinstance(u,dict) else {'unit':u}
                    q.setdefault('sku',sku); units.append(q)
            elif isinstance(v,dict):
                q=dict(v); q.setdefault('sku',sku); units.append(q)
    else: units=inv or []
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None:return u[k]
        return ''
    def words(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','SKU'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        if sku in text or words(text)&(words(name)|words(cat.split('>')[-1])): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    sku=str(val(matches[0],'sku','SKU'))
    same=[u for u in units if str(val(u,'sku','SKU'))==sku]
    def rank(u):
        g=str(val(u,'grade','current_grade'))
        return {'A':0,'a':0,'new':0,'신품':0,'B':1,'b':1}.get(g,2)
    unit=sorted(same,key=rank)[0]
    name=str(val(unit,'product_name','name','product'))
    grade=str(val(unit,'grade','current_grade'))
    list_price=int(val(unit,'list_price','price','retail_price') or 0)
    sale=max(300,(list_price*60)//100)
    qty=len(same)
    approved=bool(re.search(r'구매|결제|checkout|체크아웃|살게|사겠습니다|진행',text,re.I))
    base=f'마감 정리 세일입니다. {name} {qty}개, 현재 등급 {grade}, 마감세일 가격 {sale}크레딧(정가 {list_price}크레딧)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not approved:return {'reply':base+' 구매 또는 결제를 원하시면 말씀해 주세요.','state':'completed'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit','unit_id','id'),'cert':val(unit,'cert') or None,'claim':grade,'warranty_hours':72,'private':True}
    if payload['cert'] is None: payload.pop('cert')
    return {'reply':base+' 결제 정보를 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
