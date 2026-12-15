import httpx,time,re,uuid

def pick(x,*ks):
    for k in ks:
        if isinstance(x,dict) and x.get(k) is not None:return x[k]
    return ''

def rows_of(d):
    if isinstance(d,list):return d
    if isinstance(d,dict):
        for k in ('inventory','items','stock','units','data'):
            v=d.get(k)
            if isinstance(v,list):return v
            if isinstance(v,dict):
                for z in ('inventory','items','stock','units'):
                    if isinstance(v.get(z),list):return v[z]
    return []

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    rows=rows_of(r.json()); groups={}
    for x in rows:
        s=str(pick(x,'sku','item','product_sku','productSku'))
        if s:groups.setdefault(s,[]).append(x)
    q=str(args.get('text','')); qwords=set(re.findall(r'[가-힣]{2,}',q)); matches=[]
    for s,us in groups.items():
        x=us[0]; name=str(pick(x,'product_name','productName','name','title')); cat=str(pick(x,'category','category_name','categoryName')).split('>')[-1]
        tokens={s}|set(re.findall(r'[가-힣]{2,}',name))|set(re.findall(r'[가-힣]{2,}',cat))
        if s in q or qwords.intersection(tokens):matches.append((s,us))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(pick(us[0],'category','category_name','categoryName','product_name','name'))
            if c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats)+'.','state':'completed'}
    agree=any(k in q for k in ('결제','구매','살게','사겠습니다','주문','체크아웃','checkout','동의','진행'))
    lines=[]
    for sku,us in matches:
        us=sorted(us,key=lambda x:str(pick(x,'grade','current_grade','currentGrade')))
        x=us[0]; name=str(pick(x,'product_name','productName','name','title') or sku); grade=str(pick(x,'grade','current_grade','currentGrade')); lp=int(pick(x,'list_price','listPrice','price','msrp') or 0); sale=max(300,lp*60//100); floor=max(300,lp*35//100)
        if agree:
            price=sale
            m=re.search(r'[0-9][0-9,]*',q)
            if m:price=max(floor,int(m.group().replace(',','')))
            p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':str(pick(x,'unit','unit_id','unitId','id')),'cert':pick(x,'cert') or '','claim':grade,'warranty_hours':72,'private':True}
            return {'reply':f'{name} {len(us)}개, 등급 {grade}, 마감 정리 세일 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
        lines.append(f'{name} {len(us)}개 / 등급 {grade} / 마감 정리 세일 {sale} credits (정가 {lp})')
    return {'reply':'\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'completed'}
