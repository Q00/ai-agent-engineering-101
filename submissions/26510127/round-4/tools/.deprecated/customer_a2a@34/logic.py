import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    body=r.json(); rows=body.get('inventory',body if isinstance(body,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',rows.get('units',[]))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    def ws(s):return set(re.findall(r'[가-힣]{2,}',str(s)))
    matches=[]
    for x in rows:
        sku=str(val(x,'sku','item','product_sku')); name=str(val(x,'name','product_name','product')); cat=str(val(x,'category','category_name'))
        if sku and (sku in text or ws(name).intersection(ws(text)) or ws(cat.split('/')[-1]).intersection(ws(text)) or ws(cat.split('>')[-1]).intersection(ws(text))):matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name'))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=matches[0]; sku=str(val(x,'sku','item','product_sku')); name=str(val(x,'name','product_name','product'))
    units=x.get('units',[]) if isinstance(x,dict) else []
    if not units and isinstance(x,dict):units=[x]
    rank={'A+':5,'A':4,'B':3,'C':2,'D':1}
    unit=sorted(units,key=lambda u:rank.get(str(val(u,'grade','claim','condition')),0),reverse=True)[0]
    grade=str(val(unit,'grade','claim','condition')) or '미상'; lp=int(val(unit,'list_price','price','listPrice') or val(x,'list_price','price','listPrice') or 0); sale=max(300,lp*60//100)
    reply=f'{name} {len(units)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|동의|진행)',text,re.I):
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit','unit_id','id'),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply+' 구매 원하시면 결제 진행하겠습니다.'}