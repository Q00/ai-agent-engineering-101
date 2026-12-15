import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status()
    body=r.json(); rows=body.get('inventory',body if isinstance(body,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',rows.get('stock',[]))
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def ws(s):return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    matches=[]
    for x in rows:
        sku=str(v(x,'sku','item','product_sku') or '');name=str(v(x,'product_name','name','product') or '')
        cat=str(v(x,'category','category_name') or '').split('>')[-1].split('/')[-1].strip()
        if (sku and sku in text) or ((ws(name)|ws(cat))&ws(text)):matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(v(x,'category','category_name') or '').split('>')[-1].split('/')[-1].strip()
            if c and c not in cats:cats.append(c)
        return {'reply':'마감 정리 세일 안내입니다. 현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'completed'}
    x=matches[0];sku=str(v(x,'sku','item','product_sku') or '');name=str(v(x,'product_name','name','product') or sku)
    raw=v(x,'units','stock','quantity','qty','count'); units=raw if isinstance(raw,list) else []
    if not units: units=x.get('items',x.get('units_list',[])) if isinstance(x,dict) else []
    count=len(units) if units else int(raw or 0); lp=int(v(x,'list_price','price','msrp','original_price') or 0)
    sale=max(300,lp*60//100); floor=max(300,lp*35//100); grade=str(v(x,'grade','current_grade','condition') or '미확인')
    nums=[int(n) for n in re.findall(r'(?<![0-9])([0-9]{3,})(?![0-9])',text)]; price=nums[-1] if nums and floor<=nums[-1]<=sale else sale
    reply=f'{name} {count}개, 현재 등급 {grade}, 마감 정리 세일가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agreed=bool(re.search(r'(구매|살게|결제|checkout|구매할|진행)',text,re.I))
    if agreed and count>0 and units:
        u=sorted(units,key=lambda z:str(v(z,'grade','current_grade','condition') or ''))[0]
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':str(v(u,'unit','unit_id','id')),'cert':u.get('cert') if isinstance(u,dict) and 'cert' in u else None,'claim':str(v(u,'grade','current_grade','condition') or grade),'warranty_hours':72,'private':True}
        return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply+' 결제하시면 바로 checkout을 발급해 드립니다.','state':'input_required'}