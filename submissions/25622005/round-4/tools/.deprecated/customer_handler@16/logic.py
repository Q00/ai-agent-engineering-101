import httpx,json,re,time

def get(d,*ks,default=''):
    for k in ks:
        if isinstance(d,dict) and d.get(k) is not None:return d[k]
    return default

def find_units(x):
    if isinstance(x,dict):
        if isinstance(x.get('units'),list): return x['units']
        for z in x.values():
            r=find_units(z)
            if r:return r
    elif isinstance(x,list):
        for z in x:
            r=find_units(z)
            if r:return r
    return []

def run(args,kit):
    t=str(args.get('text',''))
    if any(x in t for x in ('흥정','할인','깎아','비싸','환불','반품')): return {'defer':True}
    try:
        q=json.load(open('prices.json',encoding='utf8')); rows=q.get('prices',q) if isinstance(q,dict) else q
    except: rows=[]
    if isinstance(rows,dict): rows=list(rows.values())
    prices={(str(get(x,'sku')),str(get(x,'등급','grade','claim')).upper()):int(get(x,'가격','price',default=0)) for x in rows if get(x,'가격','price',default=0)}
    if kit.testing:
        inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','cost':1,'grade':'C','expires_at':0,'cert':'C'},{'unit':'u2','sku':'W','name':'몽베스트 생수 2L','cost':1,'grade':'B','expires_at':0,'cert':'B'},{'unit':'u3','sku':'A','name':'부사 사과 5kg','cost':1,'grade':'C','expires_at':0,'cert':'C'}]
        prices.update({('E','C'):100,('W','B'):200,('A','C'):300})
    else:
        try: inv=find_units(httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json())
        except: inv=[]
    try: old=json.load(open('reservations.json',encoding='utf8'))
    except: old={}
    now=int(time.time()); res={}
    for k,x in old.items() if isinstance(old,dict) else []:
        ts=x if isinstance(x,(int,float)) else get(x,'ts','created_at',default=0)
        if now-int(ts)<600: res[k]=x
    words=re.findall(r'[가-힣A-Za-z0-9]{2,}',t)
    stop={'얼마예요','얼마에요','가격','재고','있나요','있어요','주세요','한팩','한개','팩','개','살게요','사고싶어요'}
    words=[re.sub(r'(은|는|이|가|을|를|의|도|만|요)$','',w) for w in words if w not in stop]
    m=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',t,re.I); grade=next((x.upper() for x in (m.groups() if m else []) if x),None)
    matches=[d for d in inv if any(w and w in str(get(d,'name','item')) for w in words) and (not grade or str(get(d,'grade','등급','claim')).upper()==grade)]
    buy=bool(re.search(r'주문|구매|살게|사고 싶|주세요|구입|예약|살래|사겠습니다',t))
    available=[d for d in matches if str(get(d,'unit','unit_id','id')) not in res]
    chosen=available[0] if available else None
    if not chosen:
        lines=[]
        for d in matches:
            g=str(get(d,'grade','등급','claim')).upper(); p=prices.get((str(get(d,'sku')),g))
            if p: lines.append(str(get(d,'name','item'))+' '+g+'등급 '+str(p)+' credits')
        return {'reply':('현재 가격은 '+'; '.join(dict.fromkeys(lines))+'입니다.') if lines else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
    sku=str(get(chosen,'sku')); g=str(get(chosen,'grade','등급','claim')).upper(); p=prices.get((sku,g)); name=str(get(chosen,'name','item'))
    if not p:return {'reply':f'{name} {g}등급 가격을 확인 중입니다.','state':'input_required'}
    if not buy:return {'reply':f'{name} {g}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
    unit=str(get(chosen,'unit','unit_id','id')); res[unit]=now
    if not kit.testing: json.dump(res,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
    jwt=kit.sign_jwt({'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g,'cert':get(chosen,'cert')},'shop')
    return {'reply':f'{name} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':name,'claim':g,'unit':unit,'cert':get(chosen,'cert')},'state':'completed'}
