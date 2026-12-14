import httpx,json,re,time

def val(d,*ks,default=''):
    for k in ks:
        if isinstance(d,dict) and d.get(k) is not None:return d[k]
    return default

def run(args,kit):
    text=str(args.get('text',''))
    if any(x in text for x in ('흥정','할인','깎아','비싸','환불','반품','불만')): return {'defer':True}
    try:
        pb=json.load(open('prices.json',encoding='utf8')); rows=pb.get('prices',pb) if isinstance(pb,dict) else pb
    except Exception: rows=[]
    if isinstance(rows,dict): rows=list(rows.values())
    price={(str(val(x,'item','name')),str(val(x,'grade','claim')).upper()):int(val(x,'price',default=0)) for x in rows if val(x,'price',default=0)}
    if kit.testing:
        inv=[{'sku':'W','item':'생수','unit':'u1','claim':'B','qty':1},{'sku':'E','item':'계란','unit':'u2','claim':'A','qty':1}]
        price.setdefault(('생수','B'),4280); price.setdefault(('계란','A'),10180)
    else:
        try:
            z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
            inv=z if isinstance(z,list) else z.get('inventory',z.get('items',[]))
        except Exception: inv=[]
    try:r=json.load(open('reservations.json',encoding='utf8'))
    except Exception:r={}
    avail=[d for d in inv if str(val(d,'unit','unit_id','id')) not in r and float(val(d,'qty','quantity','available',default=1) or 0)>0]
    grade=None
    m=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',text,re.I)
    if m: grade=next(x for x in m.groups() if x).upper()
    def name(d): return str(val(d,'item','name','product'))
    chosen=next((d for d in avail if name(d) in text and (not grade or str(val(d,'claim','grade')).upper()==grade)),None)
    buy=bool(re.search(r'주문|구매|살게|사고 싶|주세요|구입|예약|살래',text))
    if not chosen:
        lines=[]
        for n in sorted(set(name(d) for d in avail)):
            q=[]
            for d in avail:
                g=str(val(d,'claim','grade')).upper(); p=price.get((n,g))
                if p and (g,p) not in q:q.append((g,p))
            if q and (n in text or any(x in text for x in ('가격','얼마','있나요','있어'))): lines.append(n+': '+', '.join(g+'등급 '+str(p)+' credits' for g,p in q))
        return {'reply':('현재 가격은 '+'; '.join(lines)+'입니다.') if lines else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
    n=name(chosen); g=str(val(chosen,'claim','grade')).upper(); p=price.get((n,g))
    if not p:return {'reply':f'{n} {g}등급 가격을 확인 중입니다.','state':'input_required'}
    if not buy:return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
    unit=str(val(chosen,'unit','unit_id','id')); sku=str(val(chosen,'sku','id')); now=int(time.time())
    payload={'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g}
    jwt=kit.sign_jwt(payload,'shop'); r[unit]=now
    if not kit.testing: json.dump(r,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
    return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':n,'claim':g,'unit':unit},'state':'completed'}
