import httpx, uuid, time, re, datetime

def _expired(cert):
    if not cert: return False
    s=str(cert)
    for fmt in ('%Y-%m-%d','%Y/%m/%d','%Y-%m-%dT%H:%M:%S'):
        try: return datetime.datetime.strptime(s[:len(fmt)],fmt).date() < datetime.date.today()
        except Exception: pass
    return False

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if kit.testing:
        units=[{'sku':'water','unit':'WATER-C-001','grade':'C','cert':'2099-12-31','price':2850},{'sku':'water','unit':'WATER-B-001','grade':'B','cert':'2099-12-31','price':3100}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    rawsku=str(data.get('sku') or '').strip().lower()
    combined=text.lower()
    if rawsku: sku=rawsku
    elif any(x in combined for x in ('생수','물','water')): sku='water'
    else: sku=''
    if not sku: return {'state':'rejected','reply':'판매 중인 생수 SKU 또는 상품명을 확인해 주세요.'}
    grade=str(data.get('grade') or '').upper().strip()
    if not grade:
        m=re.search(r'([ABC])\s*등급',text,re.I); grade=m.group(1).upper() if m else ''
    m=re.search(r'(\d+)\s*(?:개|병|units?)?',text,re.I); qty=int(data.get('qty') or (m.group(1) if m else 1))
    if qty<1: return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    candidates=[u for u in units if not _expired(u.get('cert')) and (sku in str(u.get('sku','')).lower() or sku in str(u.get('name','')).lower()) and (not grade or str(u.get('grade','')).upper()==grade)]
    if len(candidates)<qty: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 재고가 부족합니다.'}
    u=candidates[0]; price=int(u.get('price') or u.get('sell_price') or 0)
    if price<=0: return {'state':'rejected','reply':'현재 판매 가격이 설정되지 않은 상품입니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 1개 주문을 확인했습니다. 결제 정보를 전달합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
