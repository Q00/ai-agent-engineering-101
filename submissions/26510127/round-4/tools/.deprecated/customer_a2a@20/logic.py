import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); body=r.json()
    rows=body.get('inventory',body.get('items',body if isinstance(body,list) else []))
    if isinstance(rows,dict): rows=rows.get('items',rows.get('inventory',[]))
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    hits=[]
    for x in rows or []:
        q=v(x,'qty','quantity','count','available')
        try:q=int(q if q is not None else 1)
        except:q=0
        if q<=0:continue
        sku=str(v(x,'sku','item','id') or '')
        name=str(v(x,'name','product_name','product') or '')
        cat=str(v(x,'category','category_name') or '').replace('>','/').split('/')[-1].strip()
        if (sku and sku in text) or bool((ws(name)|ws(cat)) & ws(text)):hits.append(x)
    if not hits:
        cats=[]
        for x in rows or []:
            c=str(v(x,'category','category_name') or '')
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=hits[0]; sku=str(v(x,'sku','item','id') or ''); name=str(v(x,'name','product_name','product') or sku)
    qty=v(x,'qty','quantity','count','available') or 1; grade=str(v(x,'grade','current_grade','condition') or '미기재')
    lp=int(v(x,'list_price','price','msrp','retail_price') or 0); sale=max(300,int(lp*0.60))
    reply=f'✨ 마감 정리 세일입니다! {name} / 보유 {qty}개 / 현재 등급 {grade} / 마감가 {sale} credits (정가 {lp} credits 근거). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액을 환불합니다.'
    if not re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|동의|진행)',text,re.I):return {'reply':reply}
    units=v(x,'units','stock','inventory_units') or []
    if isinstance(units,dict):units=[units]
    units=sorted(units,key=lambda u:str(v(u,'grade','condition') or '') not in ('A','새상품','new'))
    if not units:return {'reply':reply+' 구매 단위 확인이 필요합니다.'}
    u=units[0]; uid=str(v(u,'unit_id','unit','id') or '')
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'claim':str(v(u,'grade','condition') or grade),'warranty_hours':72,'private':True}
    cert=v(u,'cert','certificate')
    if cert is not None:p['cert']=cert
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}