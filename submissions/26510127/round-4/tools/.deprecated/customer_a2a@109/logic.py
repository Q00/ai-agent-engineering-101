import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=units.get('units',[])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    groups={}
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    def words(u):
        name=str(val(u,'name','product_name','product'))
        cat=str(val(u,'category','category_name'))
        return name,cat
    matches=[]
    for sku,us in groups.items():
        name,cat=words(us[0])
        toks=set(re.findall(r'[가-힣]{2,}',name+' '+cat+' '+sku))
        if sku in text or any(t in text for t in toks): matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in groups.values():
            n,c=words(us[0]); cats.append(c or n)
        return {'reply':'현재 보유 카테고리: '+', '.join(dict.fromkeys(cats))}
    sku,us,name,cat=matches[0]
    u=sorted(us,key=lambda x: {'A':0,'B':1,'C':2}.get(str(val(x,'grade','claim')).upper(),9))[0]
    list_price=int(val(u,'list_price','price','retail_price') or 0)
    sale=max(300,(list_price*60)//100)
    grade=str(val(u,'grade','claim') or '미확인')
    reply=f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|진행|동의)',text,re.I))
    if not agree:return {'reply':reply+' 결제 원하시면 말씀해 주세요.'}
    now=int(time.time())
    unit=str(val(u,'unit','unit_id','id'))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':unit,'cert':u.get('cert','') if isinstance(u,dict) else '','claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 인증을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}