import httpx, uuid, time, re, datetime

def expired(u):
    for k in ('expiry','expires_at','expiration','best_before'):
        v=u.get(k)
        if not v: continue
        try:
            if isinstance(v,(int,float)): return v < time.time()
            d=datetime.datetime.fromisoformat(str(v).replace('Z','+00:00'))
            if d.tzinfo is None: d=d.replace(tzinfo=datetime.timezone.utc)
            return d.timestamp() < time.time()
        except Exception: pass
    return False

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') if isinstance(args.get('data'),dict) else {}
    sku=str(data.get('sku') or '').strip()
    grade=str(data.get('grade') or data.get('claim') or '').upper().strip()
    qty=int(data.get('qty') or data.get('quantity') or 1)
    if qty < 1: return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    if not sku:
        low=text.lower()
        if any(x in low for x in ('생수','물','water','bottled water')): sku='water'
        elif '쌀' in text or 'rice' in low: sku='rice'
        elif any(x in text for x in ('계란','달걀')) or 'egg' in low: sku='egg'
        elif '김치' in text or 'kimchi' in low: sku='kimchi'
        else:
            m=re.search(r'\b[A-Za-z0-9][A-Za-z0-9_-]{2,}\b',text)
            if m: sku=m.group(0)
    if not sku: return {'state':'rejected','reply':'상품명을 확인할 수 없습니다.'}
    if not grade:
        m=re.search(r'([ABC])\s*등급',text,re.I)
        if m: grade=m.group(1).upper()
    if kit.testing:
        units=[{'sku':'WATER-C','unit':'u-water-1','grade':'C','cert':'cert-water-1','name':'생수','price':2850,'cost':2000},{'sku':'RICE-B','unit':'u-rice-1','grade':'B','cert':'cert-rice-1','name':'쌀','price':3100,'cost':2400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    found=[]
    for u in units:
        us=str(u.get('sku','')).lower(); name=str(u.get('name','')).lower(); q=sku.lower()
        ok=(q==us or q in us or q in name or (q in ('water','생수','물') and ('water' in us or '생수' in name)))
        if ok and (not grade or str(u.get('grade','')).upper()==grade) and not expired(u): found.append(u)
    if len(found)<qty: return {'state':'rejected','reply':'요청 수량의 유효한 재고가 없습니다.'}
    u=found[0]
    try: price=int(args.get('price',data.get('price',u.get('price') or u.get('selling_price') or 0)))
    except Exception: price=0
    cost=int(u.get('cost') or u.get('unit_cost') or 0)
    if price<=0 or (cost and price<=cost): return {'state':'rejected','reply':'현재 가격으로는 거래할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 1개, {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
