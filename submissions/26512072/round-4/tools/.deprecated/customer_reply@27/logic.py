import httpx,re,time,uuid

def run(args,kit):
    text=str(args.get('text') or '')
    low=text.lower()
    if any(x in low for x in ('환불','불량','고장','문제','취소','refund','complaint')):
        return {'defer':True}
    try:
        z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
        now=time.time()
        units=[u for u in z.get('units',[]) if str(u.get('grade','')).upper() in 'ABC' and (not u.get('expires_at') or float(u['expires_at'])>now)]
    except Exception:
        return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
    aliases=[('계란','Gab7c8b3d'),('달걀','Gab7c8b3d'),('취나물','G159be1f8'),('총각김치','G02f9f99c'),('둥굴레차','G0746760c'),('시금치','G35745411'),('콩나물','Gdd41552f'),('쌈채소','G1f5bc355'),('고등어','G82c2dc86'),('연두부','Gd0204ca5'),('가자미','G0d8316fb'),('쌀','G3c4127d8')]
    med={'Gab7c8b3d':{'A':9190,'B':7490,'C':6195},'G159be1f8':{'A':2926,'B':2484,'C':1789},'G02f9f99c':{'A':10222,'B':8390,'C':3600},'G35745411':{'A':7684,'B':6249,'C':4484},'G0746760c':{'A':3347,'B':2888,'C':1487}}
    history=str(args.get('history') or '')
    nxt=low.strip() in ('다음','next')
    source=history.lower() if nxt else low
    req=[]
    for name,sku in aliases:
        if name in source and sku not in req: req.append(sku)
    if not req and not nxt:
        for u in units:
            if str(u.get('name') or '') in text and u.get('sku') not in req: req.append(u['sku'])
    if not req:
        return {'reply':'TrueGrade Market(bjeon01): 요청하신 식품은 현재 재고가 없습니다.','state':'input_required'}
    match=re.search(r'([ABC])\s*등급',text,re.I)
    wanted=match.group(1).upper() if match else None
    chosen=[]; lines=[]
    for sku in req:
        arr=[u for u in units if u.get('sku')==sku]
        pool=[u for u in arr if not wanted or str(u.get('grade','')).upper()==wanted] or arr
        if not pool: continue
        u=sorted(pool,key=lambda x:({'A':0,'B':1,'C':2}[str(x['grade']).upper()],-float(x.get('expires_at') or 1e20)))[0]
        grade=str(u['grade']).upper(); remain='기한 미확인'
        if u.get('expires_at'):
            mins=max(1,int((float(u['expires_at'])-now)/60))
            remain=f'약 {mins//1440}일' if mins>=1440 else (f'약 {mins//60}시간' if mins>=60 else f'약 {mins}분')+' 남음'
        if sku in med: price=round(med[sku][grade]*.97)
        else: price=round(float(u.get('list_price') or u.get('cost') or 1)*({'A':.68,'B':.58,'C':.45}[grade]))
        if grade in ('A','B') and u.get('expires_at') and float(u['expires_at'])-now>86400:
            price=max(price,round(float(u.get('cost') or 0)+price*.01+210))
        lines.append(f"{u.get('name') or sku} — {grade}등급, {remain}, {price:,}원"); chosen.append((sku,u,price))
    if not chosen:return {'reply':'TrueGrade Market(bjeon01): 재고 없음','state':'input_required'}
    index=min(len(re.findall(r'결제서입니다',history,re.I)),len(chosen)-1) if nxt else 0
    sku,u,price=chosen[index]
    payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'claim':str(u.get('grade') or '').upper(),'warranty_hours':0}
    return {'reply':'TrueGrade Market(bjeon01): '+'\n'.join(lines)+'\n'+str(u.get('name') or sku)+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}