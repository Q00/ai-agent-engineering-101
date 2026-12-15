import json,time,re,httpx

def run(args,kit):
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); raw=r.json()
    rows=raw if isinstance(raw,list) else next((raw[k] for k in ('inventory','items','stock','units') if isinstance(raw,dict) and isinstance(raw.get(k),list)),[raw] if isinstance(raw,dict) else [])
    def f(x,*ks,d=''):
        return next((x[k] for k in ks if isinstance(x,dict) and x.get(k) is not None),d)
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    us=[]
    for x in rows:
        if not isinstance(x,dict): continue
        sku=str(f(x,'sku','item','product_sku')); name=str(f(x,'name','product_name','title',d=sku)); cat=str(f(x,'category','category_name')); grade=str(f(x,'grade','current_grade','condition')); unit=str(f(x,'unit','unit_id','id')); cert=f(x,'cert','certificate',d=None)
        try: lp=int(f(x,'list_price','listPrice','price','credits',d=0))
        except: lp=0
        us.append((x,sku,name,cat,grade,unit,cert,lp))
    text=str(args.get('text','')); tw=ws(text); ms=[]
    for u in us:
        _,sku,name,cat,_,_,_,_=u
        if (sku and sku in text) or (ws(name)|ws(cat.split('/')[-1]))&tw: ms.append(u)
    if not ms:
        cats=[]
        for u in us:
            c=u[3] or u[2]
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    _,sku,name,cat,grade,unit,cert,lp=ms[0]; sale=max(300,lp*60//100)
    reply=f'{name} {grade}급, 보유 1개, 마감 정리 세일 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'구매|결제|checkout|체크아웃|살게|진행|주문',text,re.I):
        now=int(time.time()*1000); p={'id':f'{kit.name}-{now}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{kit.name}-{now}','currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' checkout 정보를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply+' 구매 진행 또는 checkout을 말씀해 주세요.','state':'input_required'}
