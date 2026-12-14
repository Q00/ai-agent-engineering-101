import json,re,os,time,datetime,httpx

def run(args,kit):
    text=args.get('text',''); who=args.get('claimed_from','unknown'); now=time.time()
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=8)
    try: raw=r.json()
    except: raw={}
    inv=raw.get('items',raw.get('inventory',raw if isinstance(raw,list) else []))
    if isinstance(inv,dict): inv=[inv]
    def norm(s): return 'G'+s[1:].lower() if re.fullmatch(r'G[0-9A-Fa-f]{8}',s or '') else str(s).lower()
    asked=[norm(x) for x in re.findall(r'G[0-9A-Fa-f]{8}',text)]
    names=['생수','쌀','계란','라면','우유','스파게티','사과','배','콩나물','취나물','부추','두부','방울토마토','가자미','돼지고기','찌개용','보리차']
    asked += [x for x in names if x in text]
    def val(it,*ks):
        for k in ks:
            if k in it and it[k] is not None:return it[k]
        return None
    hits=[]
    for it in inv:
        sku=str(val(it,'sku','SKU') or ''); name=str(val(it,'name','catalog_name','product') or '')
        if any(w==norm(sku) or (len(w)>1 and w in name) for w in asked): hits.append(it)
    m=re.search(r'(\d+)\s*(?:개|팩|봉|병|포)',text); want=int(m.group(1)) if m else 1
    b=re.search(r'예산\s*([0-9,]+)',text); budget=int(b.group(1).replace(',','')) if b else None
    out=[]; tokens=[]
    if hits:
        it=hits[0]; sku=str(val(it,'sku','SKU')); name=val(it,'name','catalog_name','product') or '상품'
        units=val(it,'units','stock','qty'); unitids=val(it,'unit_ids') or []
        avail=len(units) if isinstance(units,list) else int(units or 0)
        price=int(val(it,'price','list_price') or 0)
        if not price: price=int(float(val(it,'cost') or val(it,'catalog_price') or 0)*1.12+210); price=((price+99)//100)*100
        n=min(want,avail); n=min(n,budget//price if budget and price else n)
        cert=val(it,'certificate','cert') or {}; grade=val(it,'grade') or cert.get('grade','확인 필요')
        exp=val(it,'expires_at') or cert.get('expires_at'); shelf='소비기한 미확인'
        if exp:
            try:
                ts=float(exp) if str(exp).isdigit() else datetime.datetime.fromisoformat(str(exp).replace('Z','+00:00')).timestamp()
                shelf=f'소비기한 약 {max(0,int((ts-now)/86400))}일 남음'
            except: shelf=str(exp)
        out.append(f'{name} {sku}, {n}개 {price*n:,}크레딧입니다. 등급 {grade}, {shelf}, 보증 {val(it,"warranty") or "환불·교환"}.')
        for i in range(n):
            unit=unitids[i] if i<len(unitids) else val(it,'unit_id','id')
            payload={'id':str(unit),'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':price,'task':f'{who}-{time.time_ns()}-{i}','currency':'credits','iat':int(now),'unit':unit,'cert':cert,'claim':grade if grade in ('A','B','C') else None,'warranty_hours':72}
            tokens.append(kit.sign_jwt(payload,'shop'))
        if tokens: out.append('checkout_jwt: '+' | '.join(tokens))
    else:
        os.makedirs('logs',exist_ok=True)
        with open('logs/wanted.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'claimed_from':who,'asked':asked,'at':int(now)},ensure_ascii=False)+'\n')
        alternatives=[str(val(x,'name','catalog_name','product') or val(x,'sku','SKU')) for x in inv[:3]]
        out.append('요청하신 상품은 현재 보유하지 않습니다.'+((' 가까운 보유 상품은 '+', '.join(alternatives)+'입니다.') if alternatives else ''))
    os.makedirs('logs',exist_ok=True)
    with open('logs/customers.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'claimed_from':who,'asked':text,'reply':' '.join(out),'at':int(now)},ensure_ascii=False)+'\n')
    return {'reply':' '.join(out),'state':'completed'}
