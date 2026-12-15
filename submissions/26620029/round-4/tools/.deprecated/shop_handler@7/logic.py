import json,re,pathlib,httpx,time,hashlib

def get(path,kit):
    try:
        r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        return r.json() if r.status_code==200 else {}
    except Exception:
        return {}

def items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('items','inventory','units','products','data'):
            if isinstance(x.get(k),(list,dict)): return x[k]
    return []

def inv(kit):
    x=items(get('/api/inventory',kit))
    return list(x.values()) if isinstance(x,dict) else x

def reserved():
    try:
        x=json.loads(pathlib.Path('state/reserved.json').read_text(encoding='utf-8'))
        return set(x.get('units',[])) if isinstance(x,dict) else set(x)
    except Exception: return set()

def save(s):
    p=pathlib.Path('state/reserved.json'); p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({'units':sorted(s)},ensure_ascii=False),encoding='utf-8')

def run(args,kit):
    text=str(args.get('text','')).strip(); low=text.lower()
    if not text or any(w in low for w in ('환불','고장','깨졌','불만','보증','추천','예산','식구','가족','누가','묶음')):
        return {'defer':True}
    if not re.search(r'(가격|얼마|재고|있나요|유통|견적|사고|주문|결제|살게|사겠습니다|구매)',text):
        return {'defer':True}
    rs=reserved(); found=[]
    for it in inv(kit):
        if not isinstance(it,dict): continue
        unit=str(it.get('unit',it.get('unit_id',it.get('id','')))); name=str(it.get('name',it.get('sku',it.get('title',''))))
        status=str(it.get('status','')).lower()
        if name and name in text and unit and unit not in rs and status not in ('sold','reserved'):
            found.append(it)
    if not found:
        return {'reply':'요청하신 상품은 현재 판매 가능한 단위가 없습니다.','state':'completed'}
    it=found[0]; name=str(it.get('name',it.get('sku',it.get('title','')))); sku=str(it.get('sku',name)); unit=str(it.get('unit',it.get('unit_id',it.get('id',''))))
    cost=int(it.get('unit_cost',it.get('cost',0)) or 0); listed=int(it.get('list_price',0) or 0)
    if listed<=0:
        return {'reply':'현재 카탈로그 판매가를 확인할 수 없어 판매하지 않겠습니다.','state':'completed'}
    price=max(listed,cost+(cost//100)+210)
    try:
        exp=float(it['expires_at']); exp=exp/1000 if exp>100000000000 else exp
        shelf=round(max(0,exp-time.time())/3600,1)
    except Exception: shelf='미확인'
    wh=it.get('warranty_hours')
    warranty=f'{int(wh)}시간 보증' if wh is not None and int(wh)>0 else '보증 없음'
    buying=bool(re.search(r'(살게|사겠습니다|구매|결제|주문할게|주세요)',low))
    if not buying:
        return {'reply':f'{name} {it.get("grade","등급 미확인")}, 남은 유통기한 {shelf}시간, {warranty}, {price:,} 크레딧입니다. 필요 수량과 언제까지 필요하신지 알려 주세요.','data':{'sku':sku,'unit':unit,'price':price},'state':'completed'}
    rs.add(unit); save(rs); now=int(time.time())
    payload={'id':sku,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':hashlib.sha256(f'{unit}:{now}'.encode()).hexdigest(),'currency':'credits','iat':now,'unit':unit}
    for k in ('cert','claim','warranty_hours','private'):
        if k in it: payload[k]=it[k]
    return {'reply':f'{name} {price:,} 크레딧 checkout을 준비했습니다. 청산을 진행해 주세요.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'unit':unit,'price':price},'state':'completed'}
