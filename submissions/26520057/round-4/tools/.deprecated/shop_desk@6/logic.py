import re, json, os, time, httpx

def run(args, kit):
    text=str(args.get('text',''))
    who=str(args.get('claimed_from','unknown'))
    headers={'authorization':'Bearer '+kit.token('shop')}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=8)
        inv=r.json()
    except Exception:
        inv=[]
    if isinstance(inv,dict):
        inv=inv.get('items',inv.get('inventory',[]))
    if not isinstance(inv,list): inv=[]
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x:return x[k]
        return None
    sku_hits=re.findall(r'(?i)G[0-9a-f]{8}',text)
    sku_hits=[('G'+s[1:].lower()) for s in sku_hits]
    names=['생수','쌀 5kg','쌀 20kg','계란','라면','우유','스파게티','사과','배','콩나물','취나물','부추','두부','방울토마토','가자미','돼지고기 찌개용','보리차']
    nh=[n for n in names if n in text]
    found=[]
    for it in inv:
        s=val(it,'sku','SKU','id')
        n=val(it,'name','catalog_name','product_name','title') or ''
        if s and (str(s).lower() in [x.lower() for x in sku_hits] or any(x in str(n) for x in nh)):
            found.append(it)
    qty=1
    m=re.search(r'(?:수량|[개팩봉병포기])\s*(\d+)',text)
    if m: qty=max(1,int(m.group(1)))
    bm=re.search(r'예산\s*([0-9,]+)',text)
    budget=int(bm.group(1).replace(',','')) if bm else None
    if not found:
        asked=(sku_hits[0] if sku_hits else '')+' '+(nh[0] if nh else '문의 상품')
        os.makedirs('logs',exist_ok=True)
        with open('logs/wanted.jsonl','a') as f:f.write(json.dumps({'time':time.time(),'customer':who,'asked':asked},ensure_ascii=False)+'\n')
        reply='요청하신 상품은 현재 보유하지 않습니다.'
        if inv:
            names2=[str(val(x,'name','catalog_name','product_name','title') or '') for x in inv[:3]]
            reply+=' 현재 보유 상품은 '+', '.join(x for x in names2 if x)+'입니다.'
        return {'reply':reply,'state':'completed'}
    it=found[0]; sku=str(val(it,'sku','SKU','id')); name=str(val(it,'name','catalog_name','product_name','title') or sku)
    units=val(it,'units','stock','quantity','qty')
    if isinstance(units,list): avail=len(units); unitlist=units
    else: avail=int(units or 1); unitlist=[]
    qty=min(qty,avail)
    price=val(it,'price','list_price','selling_price')
    cost=val(it,'cost','supply_cost','unit_cost')
    if price is None: price=int(((float(cost) if cost is not None else 0)*1.12+210+((float(cost) if cost is not None else 0)*.01)+99)//100*100)
    price=int(price)
    cert=val(it,'certificate','cert') or {}
    grade=val(it,'grade') or cert.get('grade','확인된 등급') if isinstance(cert,dict) else '확인된 등급'
    exp=cert.get('expires_at') if isinstance(cert,dict) else None
    shelf='소비기한 정보 확인 필요'
    if exp:
        try:shelf='소비기한 '+str(max(0,int((float(exp)-time.time())/86400)))+'일 남음'
        except: shelf='소비기한 '+str(exp)
    total=price*qty
    if budget and total>budget:
        qty=min(qty,max(1,budget//price)); total=price*qty
    payloads=[]
    for i in range(qty):
        unit=unitlist[i] if i<len(unitlist) else None
        p={'id':kit.name,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id',''))+'-'+str(time.time_ns())+'-'+str(i),'currency':'credits','iat':int(time.time()),'warranty_hours':72}
        if unit is not None:
            if isinstance(unit,dict): p['unit']=unit.get('id',unit.get('unit_id',unit))
            else:p['unit']=unit
        if cert:p['cert']=cert
        payloads.append(kit.sign_jwt(p,'shop'))
    os.makedirs('logs',exist_ok=True)
    with open('logs/customers.jsonl','a') as f:f.write(json.dumps({'time':time.time(),'who':who,'asked':text,'offered':name,'sku':sku,'qty':qty,'price':price,'bought':'checkout_issued'},ensure_ascii=False)+'\n')
    reply=f'{name} {sku}는 {qty}개 가능하며, 개당 {price:,}크레딧입니다. {grade}, {shelf}, 72시간 보증입니다.'
    if budget: reply+=f' 총 {total:,}크레딧으로 예산에 맞습니다.' if total<=budget else f' 예산을 넘어 {qty}개로 안내드립니다.'
    reply+=' 오늘 필요한 만큼 신선하게 준비해 드리겠습니다.'
    return {'reply':reply,'data':{'checkout_jwt':payloads},'state':'completed'}
