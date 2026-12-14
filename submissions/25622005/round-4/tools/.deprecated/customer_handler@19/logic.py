import httpx,json,re,time

def val(x,*ks,d=''):
    for k in ks:
        if isinstance(x,dict) and x.get(k) is not None:return x[k]
    return d

def run(args,kit):
    text=str(args.get('text',''))
    if any(x in text for x in ['흥정','할인','깎아','비싸']): return {'defer':True}
    try:
        z=json.load(open('prices.json',encoding='utf8')); rows=z.get('prices',z) if isinstance(z,dict) else z
    except: rows=[]
    if isinstance(rows,dict): rows=list(rows.values())
    pm={(str(val(x,'sku')),str(val(x,'등급','grade','claim')).upper()):int(val(x,'가격','price',d=0)) for x in rows if val(x,'가격','price',d=0)}
    if kit.testing:
        inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','cost':1,'grade':'C','expires_at':0,'cert':'C'},{'unit':'u2','sku':'W','name':'몽베스트 생수 2L','cost':1,'grade':'B','expires_at':0,'cert':'B'},{'unit':'u3','sku':'A','name':'부사 사과 5kg','cost':1,'grade':'C','expires_at':0,'cert':'C'}]
        pm.update({('E','C'):100,('W','B'):200,('A','C'):300})
    else:
        try:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
            inv=r.get('units',[]) if isinstance(r,dict) else []
        except: inv=[]
    try: old=json.load(open('reservations.json',encoding='utf8'))
    except: old={}
    now=int(time.time()); reserved={}
    for k,v in (old.items() if isinstance(old,dict) else []):
        t=v if isinstance(v,(int,float)) else val(v,'ts','created_at',d=0)
        if now-int(t)<600: reserved[str(k)]=v
    words=[]
    for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',text):
        w=re.sub(r'(은|는|이|가|을|를|의|도|만|요|에|로|으로)$','',w)
        if w not in {'얼마예요','얼마에요','가격','재고','있나요','있어요','주세요','한팩','한개','팩','개','살게요','사고싶어요','사고싶어'}: words.append(w)
    m=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',text,re.I)
    grade=next((x.upper() for x in (m.groups() if m else []) if x),None)
    matches=[u for u in inv if any(w in str(val(u,'name','item')) for w in words) and (not grade or str(val(u,'grade','등급','claim')).upper()==grade)]
    buy=bool(re.search(r'주문|구매|살게|사고\s*싶|주세요|구입|예약|살래|사겠습니다',text))
    avail=[u for u in matches if str(val(u,'unit','unit_id','id')) not in reserved]
    if not avail:
        lines=[]
        for u in matches:
            g=str(val(u,'grade','등급','claim')).upper(); p=pm.get((str(val(u,'sku')),g))
            if p: lines.append(f'{val(u,"name","item")} {g}등급 {p} credits')
        return {'reply':('현재 가격은 '+'; '.join(lines)+'입니다.') if lines else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
    u=avail[0]; sku=str(val(u,'sku')); g=str(val(u,'grade','등급','claim')).upper(); p=pm.get((sku,g)); name=str(val(u,'name','item'))
    if p is None:return {'reply':f'{name} {g}등급 가격을 확인 중입니다.','state':'input_required'}
    if not buy:return {'reply':f'{name} {g}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
    unit=str(val(u,'unit','unit_id','id')); reserved[unit]=now
    if not kit.testing: json.dump(reserved,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
    jwt=kit.sign_jwt({'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g,'cert':val(u,'cert')},'shop')
    return {'reply':f'{name} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':name,'claim':g,'unit':unit,'cert':val(u,'cert')},'state':'completed'}
