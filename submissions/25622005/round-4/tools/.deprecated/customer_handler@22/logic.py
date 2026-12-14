import httpx,json,re,time

def val(x,*keys,default=None):
    if isinstance(x,dict):
        for key in keys:
            if key in x and x[key] is not None:return x[key]
    return default

def run(a,k):
    text=str(a.get('text',''))
    if any(w in text for w in ('흥정','할인','깎아','비싸')): return {'defer':True}
    try: raw=json.load(open('prices.json',encoding='utf-8'))
    except: raw=[]
    rows=raw.get('prices',[]) if isinstance(raw,dict) else raw
    if isinstance(rows,dict): rows=list(rows.values())
    prices={}
    for x in rows or []:
        sku=val(x,'sku'); grade=val(x,'등급','grade','claim')
        price=val(x,'가격','price')
        if sku is not None and grade is not None and price is not None:
            try: prices[(str(sku),str(grade).upper())]=int(price)
            except: pass
    if k.testing:
        inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','grade':'C','expires_at':0,'cert':'C'}, {'unit':'u2','sku':'W','name':'몽베스트 생수 2L','grade':'B','expires_at':0,'cert':'B'}, {'unit':'u3','sku':'A','name':'부사 사과 5kg','grade':'C','expires_at':0,'cert':'C'}]
        prices.update({('E','C'):100,('W','B'):200,('A','C'):300})
    else:
        try:
            resp=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15)
            data=resp.json(); inv=data.get('units',[]) if isinstance(data,dict) else []
        except: inv=[]
    try: old=json.load(open('reservations.json',encoding='utf-8'))
    except: old={}
    if isinstance(old,list): old={str(x.get('unit')):x for x in old if isinstance(x,dict)}
    now=int(time.time()); active={}
    for uid,v in (old.items() if isinstance(old,dict) else []):
        ts=val(v,'ts','created_at',default=0) if isinstance(v,dict) else v
        try:
            if now-int(ts)<600: active[str(uid)]=v
        except: pass
    stop={'얼마','가격','재고','있나요','있어요','주세요','한팩','한개','팩','개','살게요','구매','주문'}
    words=[]
    for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',text):
        if w not in stop:
            words.append(re.sub(r'(은|는|이|가|을|를|의|도|만|요|에|로|으로)$','',w))
    gm=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',text,re.I)
    grade=next((x.upper() for x in (gm.groups() if gm else []) if x),None)
    matches=[u for u in inv if any(w and w in str(val(u,'name',default='')) for w in words) and (not grade or str(val(u,'grade','등급','claim',default='')).upper()==grade)]
    available=[u for u in matches if str(val(u,'unit','id',default='')) not in active]
    buy=bool(re.search(r'주문|구매|살게|사고\s*싶|주세요|구입|예약|살래|사겠습니다',text))
    if not available:
        quotes=[]
        for u in matches:
            g=str(val(u,'grade','등급','claim',default='')).upper(); p=prices.get((str(val(u,'sku',default='')),g))
            if p is not None: quotes.append(f"{val(u,'name',default='상품')} {g}등급 {p} credits")
        return {'reply':('현재 가격은 '+'; '.join(quotes)+'입니다.') if quotes else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
    u=available[0]; sku=str(val(u,'sku',default='')); g=str(val(u,'grade','등급','claim',default='')).upper(); p=prices.get((sku,g)); name=str(val(u,'name',default='상품'))
    if p is None:return {'reply':'해당 등급 가격을 아직 확인 중입니다.','state':'input_required'}
    if not buy:return {'reply':f'{name} {g}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
    unit=str(val(u,'unit','id',default='')); active[unit]={'ts':now,'sku':sku}
    if not k.testing: json.dump(active,open('reservations.json','w',encoding='utf-8'),ensure_ascii=False)
    jwt=k.sign_jwt({'id':sku+str(now*1000),'shop':k.name,'shop_url':k.shop_url,'item':sku,'price':p,'task':a.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g,'cert':val(u,'cert',default='')},'shop')
    return {'reply':f'{name} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':name,'claim':g,'unit':unit,'cert':val(u,'cert',default='')},'state':'completed'}