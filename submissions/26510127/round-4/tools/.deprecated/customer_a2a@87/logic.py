import time,re,httpx

def units(x):
    if isinstance(x,dict):
        for k in ('units','inventory','items'):
            if isinstance(x.get(k),list): return [u for u in x[k] if isinstance(u,dict)]
        out=[]
        for v in x.values(): out += units(v)
        return out
    return [u for u in x if isinstance(u,dict)] if isinstance(x,list) else []

def val(u,*ks):
    for k in ks:
        if k in u and u[k] is not None:return u[k]
    return None

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    us=units(r.json()); ps=[]
    for u in us:
        sku=val(u,'sku','item'); name=val(u,'product_name','name') or sku; cat=str(val(u,'category') or '')
        grade=val(u,'grade','claim') or '정상'; lp=val(u,'list_price','listPrice','price')
        if sku is not None and lp is not None: ps.append((str(sku),str(name),cat,str(grade),int(lp),u))
    def terms(p):
        return [p[0]]+re.findall(r'[가-힣]{2,}',p[1])+re.findall(r'[가-힣]{2,}',p[2].split('/')[-1])
    text=str(args.get('text','')); m=[p for p in ps if any(t.lower() in text.lower() for t in terms(p))]
    if not m:
        cats=[]
        for p in ps:
            c=p[2] or p[1]
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats or ['없음']),'state':'completed'}
    sku,name,cat,grade,lp,u=m[0]; sale=max(300,(lp*60)//100); count=sum(p[0]==sku for p in ps)
    msg=f'마감 정리 세일입니다. {name}({sku}) {count}개 보유, 등급 {grade}, 정가 {lp} credits, 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|사고|살게|결제|checkout|주문|동의|사겠',text,re.I))
    if not agree:return {'reply':msg,'state':'completed'}
    unit=val(u,'unit_id','unit','id'); cert=val(u,'cert')
    payload={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':args.get('task_id') or f'task-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
