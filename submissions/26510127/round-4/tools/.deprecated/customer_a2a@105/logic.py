import time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=r.json()
    rows=inv.get('inventory',inv if isinstance(inv,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',rows.get('units',[]))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None:return x[k]
        return ''
    def words(x):
        s=str(val(x,'name','product_name'))+' '+str(val(x,'category','category_name'))
        return set(re.findall(r'[가-힣]{2,}',s))
    matches=[]
    for x in rows:
        sku=str(val(x,'sku','item','product_sku'))
        if sku and sku in text or words(x)&set(re.findall(r'[가-힣]{2,}',text)):
            matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=matches[0]
    sku=str(val(x,'sku','item','product_sku')); name=str(val(x,'name','product_name')); grade=str(val(x,'grade','current_grade','condition'))
    units=x.get('units',[]) if isinstance(x.get('units',[]),list) else []
    if not units and val(x,'unit_id','id'): units=[x]
    def rank(u): return {'new':4,'신품':4,'a':3,'A':3,'b':2,'B':2,'c':1,'C':1}.get(str(val(u,'grade','current_grade','condition')),0)
    units=sorted(units,key=rank,reverse=True)
    qty=len(units) if units else int(val(x,'qty','quantity','count') or 0)
    lp=int(float(val(x,'list_price','price','msrp') or 0)); sale=max(300,int(lp*0.6))
    reply=f'마감 정리 세일입니다! {name} {qty}개, 현재 등급 {grade}, 마감 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다(정가 {lp} credits).'
    agree=bool(re.search(r'구매|살게|결제|체크아웃|checkout|동의|진행',text,re.I))
    if not agree:return {'reply':reply}
    u=units[0] if units else x
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(u,'unit_id','id','unit'),'cert':u.get('cert','') if isinstance(u,dict) else '','claim':val(u,'grade','current_grade','condition') or grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}