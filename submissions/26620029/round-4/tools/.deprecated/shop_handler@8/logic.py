import json,re,pathlib,httpx,time,hashlib,uuid

def get(path,kit):
    try:
        r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        return r.json() if r.status_code==200 else {}
    except Exception:
        return {}

def arr(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('items','inventory','units','products','data'):
            if isinstance(x.get(k),(list,dict)): return x[k]
    return []

def inv(kit):
    x=arr(get('/api/inventory',kit)); return list(x.values()) if isinstance(x,dict) else x

def load():
    try:
        x=json.loads(pathlib.Path('state/reserved.json').read_text(encoding='utf-8'))
        if isinstance(x,dict):
            r=x.get('reservations',x.get('units',{}))
            if isinstance(r,list): return {str(u):0 for u in r}
            return {str(k):float(v) for k,v in r.items()}
    except Exception: pass
    return {}

def save(r):
    p=pathlib.Path('state/reserved.json'); p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({'reservations':r},ensure_ascii=False),encoding='utf-8')

def run(args,kit):
    text=str(args.get('text','')).strip(); low=text.lower()
    if not text or any(w in low for w in ('환불','고장','깨졌','불만','보증','추천','예산','식구','가족','누가','묶음')): return {'defer':True}
    if not re.search(r'(가격|얼마|재고|있나요|유통|견적|사고|주문|결제|살게|사겠습니다|구매)',text): return {'defer':True}
    rs=load(); now=time.time(); units=inv(kit); active={}
    for it in units:
        if not isinstance(it,dict): continue
        u=str(it.get('unit',it.get('unit_id',it.get('id','')))); st=str(it.get('status','')).lower()
        if u and st not in ('sold','settled','reserved') and u in rs and now-rs[u]<900: active[u]=rs[u]
    rs=active; save(rs)
    words=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',text) if len(w)>=2]
    found=[]
    for it in units:
        if not isinstance(it,dict): continue
        u=str(it.get('unit',it.get('unit_id',it.get('id','')))); st=str(it.get('status','')).lower()
        name=str(it.get('name',it.get('sku',it.get('title',''))))
        if u and u not in rs and st not in ('sold','settled','reserved') and name and any(w in name.lower() for w in words): found.append(it)
    if not found: return {'defer':True}
    it=found[0]; name=str(it.get('name',it.get('sku',it.get('title','')))); sku=str(it.get('sku',name)); unit=str(it.get('unit',it.get('unit_id',it.get('id',''))))
    cat=arr(get('/api/catalog',kit)); cat=list(cat.values()) if isinstance(cat,dict) else cat
    listed=0
    for c in cat:
        if isinstance(c,dict) and str(c.get('sku',c.get('name','')))==sku: listed=int(c.get('list_price',0) or 0); break
    cost=int(it.get('unit_cost',it.get('cost',0)) or 0); price=max(listed,cost+(cost//100)+210)
    if price<=0: return {'defer':True}
    try:
        e=float(it.get('expires_at')); e=e/1000 if e>100000000000 else e; shelf=round(max(0,e-time.time())/3600,1)
    except Exception: shelf='미확인'
    wh=it.get('warranty_hours'); warranty=f'{int(wh)}시간 보증' if wh else '보증 없음'
    buying=bool(re.search(r'(살게|사겠습니다|구매|결제|주문할게|주세요)',low))
    grade=it.get('grade','등급 미확인')
    if not buying: return {'reply':f'{name} {grade}, 남은 유통기한 {shelf}시간, {warranty}, {price:,} 크레딧입니다. 언제까지 필요하신가요?','data':{'sku':sku,'unit':unit,'price':price},'state':'completed'}
    rs[unit]=now; save(rs); ident=uuid.uuid4().hex
    payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':hashlib.sha256(f'{unit}:{now}'.encode()).hexdigest(),'currency':'credits','iat':int(now),'unit':unit,'claim':grade}
    if wh is not None: payload['warranty_hours']=wh
    return {'reply':f'{name} {price:,} 크레딧 checkout을 준비했습니다. 청산을 진행해 주세요.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'unit':unit,'price':price},'state':'completed'}
