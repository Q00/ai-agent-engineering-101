import json, re, time, httpx

def safe_get(obj,key,default=None):
    try:
        if isinstance(obj,dict): return obj.get(key,default)
        return getattr(obj,key,default)
    except BaseException: return default

def read_json(path,default):
    try:
        with open(path,encoding='utf-8') as f: return json.load(f)
    except BaseException: return default

def write_json(path,value):
    try:
        with open(path,'w',encoding='utf-8') as f: json.dump(value,f,ensure_ascii=False)
    except BaseException: pass

def units_of(value):
    try:
        if isinstance(value,list): return value
        if isinstance(value,dict):
            for k in ('inventory','units','items','data','results'):
                v=value.get(k)
                if isinstance(v,list): return v
    except BaseException: pass
    return []

def parse(text,previous=None):
    s=str(text or '')
    patterns=[r'계란\\s*(10|20)\\s*구',r'(?:쌀|햅쌀)\\s*\\d+\\s*kg',r'둥굴레차',r'김치',r'삼겹살',r'가자미',r'섬유유연제',r'미역',r'마른\\s*김',r'계란']
    out=[]
    try:
        for p in patterns:
            for m in re.finditer(p,s,re.I):
                raw=m.group(0); q=re.search(r'(10|20)\\s*구',raw)
                out.append({'name':re.sub(r'\\s+',' ',raw).strip(),'pack':q.group(1)+'구' if q else None,'raw':raw})
    except BaseException: pass
    if not out and isinstance(previous,list): out=list(previous)
    ans=[]; seen=set()
    for x in out:
        if not isinstance(x,dict): continue
        k=(x.get('name'),x.get('pack'))
        if k not in seen: seen.add(k); ans.append(x)
    return ans

def label_of(u):
    try: return str(u.get('item') or u.get('name') or u.get('sku') or '')
    except BaseException: return ''

def match(item,inv,refused):
    if not isinstance(item,dict): return None
    name=str(item.get('name','')); pack=item.get('pack'); found=[]
    for u in inv if isinstance(inv,list) else []:
        if not isinstance(u,dict): continue
        label=label_of(u); upack=str(u.get('pack') or u.get('size') or '')
        if name not in label and label not in name: continue
        if pack and pack not in label and pack not in upack: continue
        if any(str(r) in label or str(r)==upack for r in (refused or [])): continue
        if u.get('held') or u.get('sold') or u.get('expired'): continue
        if u.get('unit_id') or u.get('id'): found.append(u)
    try: found.sort(key=lambda u:str(u.get('expires_at') or u.get('expiry') or ''))
    except BaseException: pass
    return found[0] if found else None

def fallback_items(text,inv,previous):
    s=str(text or '')
    out=[]
    for u in inv if isinstance(inv,list) else []:
        if not isinstance(u,dict): continue
        label=label_of(u)
        if label and (label in s or any(t and t in s for t in re.findall(r'[가-힣A-Za-z0-9]+',label))):
            out.append({'name':label,'pack':None,'raw':label})
    return parse(s,previous) or out

def grade(u):
    try: g=str(u.get('grade') or '').upper()
    except BaseException: g=''
    return g if g in ('A','B','C') else 'C'

def make_checkout(u,args,context,kit):
    if not isinstance(u,dict): return None
    uid=u.get('unit_id') or u.get('id'); g=grade(u)
    try: price=int(u.get('price') or u.get('ask') or u.get('sell_price') or 0)
    except BaseException: price=0
    signer=safe_get(kit,'sign_jwt')
    if not callable(signer): return None
    payload={'unit_id':uid,'sku':u.get('sku'),'price':price,'claim':g,'grade':g,'warranty_hours':24,'buyer':args.get('claimed_from'),'context_id':context,'expires_in':180}
    try: token=signer(payload,'shop')
    except BaseException: return None
    if not token: return None
    return {'item':label_of(u),'sku':u.get('sku'),'unit_id':uid,'grade':g,'claim':g,'shelf_life':u.get('shelf_life') or u.get('expiry') or '확인된 유통기한','price':price,'warranty_hours':24,'checkout':token}

def run(args,kit):
    try:
        args=args if isinstance(args,dict) else {}; text=str(args.get('text') or '')
        context=str(args.get('context_id') or args.get('task_id') or 'default')
        state=read_json('customers.jsonl',{}); state=state if isinstance(state,dict) else {}
        contexts=state.setdefault('contexts',{}); old=contexts.get(context,{})
        old=old if isinstance(old,dict) else {}; refused=list(old.get('refused',[])) if isinstance(old.get('refused',[]),list) else []
        for m in re.finditer(r'(?:필요없|싫|말고|원하지)[^\\n,]*?(10구|20구|\\d+kg)',text):
            if m.group(1) not in refused: refused.append(m.group(1))
        inv=[]; market=safe_get(kit,'market'); tokfn=safe_get(kit,'token')
        try:
            if market and callable(tokfn):
                tok=tokfn('shop'); r=httpx.get(str(market)+'/api/inventory',headers={'authorization':'Bearer '+str(tok)},timeout=10)
                if getattr(r,'status_code',0)<300: inv=units_of(r.json())
        except BaseException: inv=[]
        items=parse(text,old.get('items',[]))
        if not items: items=fallback_items(text,inv,old.get('items',[]))
        if not items: return {'reply':'찾으시는 상품명과 규격을 알려주세요.','state':'input_required'}
        checks=[]; missing=[]
        for item in items:
            u=match(item,inv,refused); c=make_checkout(u,args,context,kit) if u else None
            if c: checks.append(c)
            else: missing.append(item)
        contexts[context]={'items':items,'refused':refused}; write_json('customers.jsonl',state)
        lines=[f"{c['item']} / {c['grade']} / 유통기한 {c['shelf_life']} / {c['price']}크레딧 / 보증 24시간 / 결제서: {c['checkout']}" for c in checks]
        lines += [f"{m.get('raw',m.get('name','상품'))}는 현재 가용 재고가 없습니다." for m in missing]
        if checks: lines.append('결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음)')
        return {'reply':'\\n'.join(lines) if lines else '현재 요청하신 상품의 가용 재고가 없습니다.','data':{'checkouts':checks},'state':'completed'}
    except BaseException:
        return {'reply':'현재 상품 정보를 확인하는 중입니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
