import re,time,uuid,httpx

def run(args,kit):
    text=str(args.get('text','')); token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=20); r.raise_for_status()
    b=r.json(); rows=b.get('inventory',b.get('items',b if isinstance(b,list) else []))
    if isinstance(rows,dict): rows=list(rows.values())
    def v(x,*ks):
        for k in ks:
            if x.get(k) is not None:return x[k]
        return ''
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    ms=[]
    for x in rows:
        if not isinstance(x,dict):continue
        sku=str(v(x,'sku','item','product_sku')); name=str(v(x,'name','product_name','title')); cat=str(v(x,'category','category_name'))
        last=re.split(r'[/>,]',cat)[-1]; hay=ws(name)|ws(last)
        if (sku and sku in text) or any(w in text for w in hay):ms.append(x)
    if not ms:
        cats=sorted({str(v(x,'category','category_name')).split('/')[-1].split('>')[-1] for x in rows if isinstance(x,dict) and v(x,'category','category_name')})
        return {'reply':'현재 보유 카테고리: '+', '.join(cats),'state':'completed'}
    x=ms[0]; sku=str(v(x,'sku','item','product_sku')); name=str(v(x,'name','product_name','title')); grade=str(v(x,'grade','current_grade','condition')); lp=int(v(x,'list_price','price','listPrice') or 0); sale=max(300,int(lp*.6))
    units=v(x,'units','stock','quantity','qty'); units=units if isinstance(units,list) else []
    count=len(units) if units else int(v(x,'quantity','qty','stock') or 0)
    msg=f'{name} {count}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불해드립니다.'
    if not re.search(r'구매|살게|살께|결제|checkout|체크아웃|동의|진행',text,re.I):return {'reply':msg,'state':'completed'}
    u=sorted(units,key=lambda z:str(v(z,'grade','current_grade','condition')),reverse=True)[0] if units else x
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(v(u,'unit','unit_id','id')),'claim':str(v(u,'grade','current_grade','condition') or grade),'warranty_hours':72,'private':True}
    if u.get('cert') is not None:p['cert']=u['cert']
    return {'reply':msg+' 결제를 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}