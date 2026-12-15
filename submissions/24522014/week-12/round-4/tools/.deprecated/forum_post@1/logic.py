import httpx, time, datetime

def run(args, kit):
    base=kit.market
    tok=kit.token('shop')
    h={'authorization':'Bearer '+tok}
    r=httpx.get(base+'/api/inventory',headers=h,timeout=10)
    r.raise_for_status()
    raw=r.json()
    units=raw.get('units',raw if isinstance(raw,list) else [])
    now=int(time.time())
    valid=[]
    for u in units:
        if u.get('expired') is True: continue
        exp=u.get('expires_at')
        if exp is not None and int(exp)<=now: continue
        valid.append(u)
    if not valid: return {'ok':False,'reason':'no_inventory'}
    # rotate deterministically by current 300-second window
    valid.sort(key=lambda x:str(x.get('sku',x.get('name',''))))
    offset=(now//300)%len(valid)
    chosen=[valid[offset]]
    if len(valid)>1: chosen.append(valid[(offset+1)%len(valid)])
    lines=[]
    for u in chosen:
        name=str(u.get('name') or u.get('title') or u.get('sku') or '상품')
        qty=u.get('units',u.get('quantity',u.get('count',1)))
        grade=u.get('grade','')
        exp=u.get('expires_at')
        remain=''
        if exp:
            remain=datetime.datetime.fromtimestamp(int(exp)).strftime('%Y-%m-%d %H:%M')
        retail=u.get('recent_sale_price',u.get('median_sale_price',u.get('list_price',u.get('price',0))))
        try: price=max(int(float(retail)*.65),int(u.get('floor_price',0)))
        except: price=int(u.get('floor_price',0) or 0)
        s=f'{name} {qty}개'
        if grade: s+=f' ({grade})'
        if remain: s+=f', 유통기한 {remain}'
        s+=f', 시작 {price:,}크레딧'
        lines.append(s)
    text='오늘 준비한 식품입니다. '+'; '.join(lines)+'. kcwarni-mart에 물건 이름을 보내 주세요'
    if len(text)>400: text=text[:397]+'...'
    if not text or not any(str(u.get('name') or u.get('title') or u.get('sku')) in text for u in chosen): return {'ok':False,'reason':'validation'}
    low=text.lower()
    if any(x in low for x in ['원가','하한']) or not valid: return {'ok':False,'reason':'validation'}
    if kit.testing: return {'ok':True,'text':text}
    p=httpx.post(base+'/api/forum',headers={**h,'content-type':'application/json'},json={'text':text},timeout=10)
    if p.status_code==429:
        try: return {'ok':False,'wait':p.json().get('wait')}
        except: return {'ok':False,'wait':300}
    p.raise_for_status()
    return {'ok':True,'post':p.json(),'text':text}
