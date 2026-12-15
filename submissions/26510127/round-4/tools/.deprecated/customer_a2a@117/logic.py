import time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    body=r.json(); items=body.get('inventory',body if isinstance(body,list) else [])
    if isinstance(items,dict): items=items.get('items',[])
    def v(x,*ks):
        for k in ks:
            if k in x:return x[k]
        return None
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    matches=[]
    for x in items:
        if int(v(x,'quantity','qty','stock','count') or 0)<=0: continue
        sku=str(v(x,'sku','item','id') or '')
        name=str(v(x,'name','product_name','product') or '')
        cat=str(v(x,'category','category_name') or '').replace('>','/').split('/')[-1].strip()
        if (sku and sku in text) or ((ws(name)|ws(cat)) & ws(text)): matches.append(x)
    if not matches:
        cats=[]
        for x in items:
            if int(v(x,'quantity','qty','stock','count') or 0)>0:
                c=str(v(x,'category','category_name') or '상품')
                if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats or ['없음'])}
    x=matches[0]; sku=str(v(x,'sku','item','id') or ''); name=str(v(x,'name','product_name','product') or sku)
    qty=int(v(x,'quantity','qty','stock','count') or 0); grade=str(v(x,'grade','current_grade','condition') or '미상')
    lp=int(v(x,'list_price','price','msrp') or 0); price=max(300,int(lp*0.6))
    units=v(x,'units','stock_units','unit_list') or []
    if isinstance(units,dict): units=list(units.values())
    unit=sorted(units,key=lambda z:str(v(z,'grade','current_grade','condition') or ''),reverse=True)[0] if units else x
    reply=f'마감 정리 세일입니다! {name} {qty}개 보유, 등급 {grade}, 마감가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    out={'reply':reply}
    if re.search(r'구매|살게|사겠습니다|결제|checkout|체크아웃|주문',text,re.I):
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':v(unit,'unit_id','unit','id') or sku,'cert':v(unit,'cert') or '','claim':str(v(unit,'grade','current_grade','condition') or grade),'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
