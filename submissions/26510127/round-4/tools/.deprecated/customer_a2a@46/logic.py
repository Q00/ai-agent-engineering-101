import httpx,time,re

def val(x,*keys,default=''):
    if isinstance(x,dict):
        for k in keys:
            if x.get(k) is not None:return x[k]
    return default

def units_of(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units','products'):
            if isinstance(x.get(k),list):return x[k]
    return []

def words(s):return set(re.findall(r'[가-힣]{2,}',s or ''))

def run(args,kit):
    text=args.get('text','')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    grouped={}
    for u in units_of(r.json()):
        sku=str(val(u,'sku','item','product_sku'))
        if sku:grouped.setdefault(sku,[]).append(u)
    asked=words(text);matches=[]
    for sku,us in grouped.items():
        u=us[0];name=str(val(u,'name','product_name','title',default=sku));cat=str(val(u,'category','category_name'))
        tail=cat.replace('\\','/').split('/')[-1].split('>')[-1].strip()
        if sku in text or asked & (words(name)|words(tail)):matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in grouped.values():
            c=str(val(us[0],'category','category_name'))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    agree=bool(re.search(r'구매|살게|살게요|결제|checkout|체크아웃|진행|동의|사겠습니다|주세요',text,re.I))
    lines=[]
    for sku,us,name in matches:
        rank={'A+':0,'A':1,'B':2,'C':3}
        u=sorted(us,key=lambda z:rank.get(str(val(z,'grade','condition')),9))[0]
        grade=str(val(u,'grade','condition'));lp=int(val(u,'list_price','price','msrp',default=0));sale=max(300,int(lp*0.60))
        lines.append(f'{name} (SKU {sku}) {len(us)}개, 등급 {grade}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if agree and len(matches)==1:
            now=int(time.time()*1000);uid=val(u,'unit_id','unit','id');cert=val(u,'cert',default='')
            payload={'id':f'{kit.name}-{now}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'{kit.name}-sale-{now}','currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
            return {'reply':' '.join(lines)+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':' '.join(lines)+' 원하시면 결제를 진행하겠습니다.','state':'input_required'}
