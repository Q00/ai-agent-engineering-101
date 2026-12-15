import json,re,math,pathlib,httpx,time,hashlib

def get(path,kit):
    try:
        r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        return r.json() if r.status_code==200 else {}
    except Exception:return {}
def items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('items','inventory','units','products','data'):
            if isinstance(x.get(k),(list,dict)): return x[k]
    return []
def inv(kit):
    x=get('/api/inventory',kit)
    z=items(x)
    return list(z.values()) if isinstance(z,dict) else z
def reserved():
    p=pathlib.Path('state/reserved.json')
    try:
        x=json.loads(p.read_text(encoding='utf-8'))
        return set(x if isinstance(x,list) else x.get('units',x.get('reserved',[])))
    except Exception:return set()
def save(s):
    p=pathlib.Path('state/reserved.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps({'units':sorted(s)},ensure_ascii=False),encoding='utf-8')
def run(args,kit):
    text=str(args.get('text','')).strip(); low=text.lower()
    if any(w in low for w in ('환불','고장','깨졌','불만','보증','추천','예산','식구','가족','누가','묶음')): return {'defer':True}
    if not text or not re.search(r'(가격|얼마|재고|있나요|유통|견적|사고|주문|결제|살게|사겠습니다|구매)',text): return {'defer':True}
    raw=inv(kit); rs=reserved(); found=[]
    for it in raw:
        if not isinstance(it,dict):continue
        name=str(it.get('name',it.get('sku',it.get('title','')))); unit=str(it.get('unit',it.get('unit_id',it.get('id',''))))
        if name and name in text and unit not in rs and str(it.get('status','')).lower() not in ('sold','reserved'): found.append(it)
    if not found:return {'reply':'요청하신 상품은 현재 판매 가능한 단위가 없습니다.','state':'completed'}
    it=found[0]; name=str(it.get('name',it.get('sku',it.get('title','')))); sku=str(it.get('sku',name)); unit=str(it.get('unit',it.get('unit_id',it.get('id',''))))
    cost=int(it.get('unit_cost',it.get('cost',0)) or 0); listed=int(it.get('list_price',it.get('price',it.get('unit_price',0))) or 0)
    price=max(listed,math.ceil((cost+210)/.99)); now=time.time(); exp=it.get('expires_at'); shelf='미확인'
    try:shelf=max(0,round((float(exp)-now)/3600,1))
    except Exception:
        try:shelf=it.get('shelf_life_hours',it.get('remaining_hours','미확인'))
        except Exception:pass
    wh=it.get('warranty_hours'); warranty=f'{wh}시간' if wh is not None else '보증 없음'
    buying=bool(re.search(r'(살게|사겠습니다|구매|결제|주문할게|주세요)',low))
    if not buying:return {'reply':f'{name} {it.get("grade","등급 미확인")}, 남은 유통기한 {shelf}시간, 보증 {warranty}, {price:,} 크레딧입니다. 필요 수량과 언제까지 필요하신지 알려 주세요.','data':{'sku':sku,'unit':unit,'price':price},'state':'completed'}
    rs.add(unit);save(rs); task=hashlib.sha256(f'{unit}:{time.time()}'.encode()).hexdigest()
    payload={'id':sku,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':int(now),'unit':unit}
    for k in ('cert','claim','warranty_hours'):
        if k in it:payload[k]=it[k]
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':f'{name} {price:,} 크레딧 checkout을 준비했습니다. 청산을 진행해 주세요.','data':{'checkout_jwt':jwt,'sku':sku,'unit':unit,'price':price},'state':'completed'}
