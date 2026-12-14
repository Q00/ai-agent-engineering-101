import httpx,time,uuid,re

def run(args,kit):
    text=str(args.get('text') or '')
    data=args.get('data') if isinstance(args.get('data'),dict) else {}
    if kit.testing:
        units=[{'sku':'G00b8acf0','name':'생수','unit':'u-c','grade':'C','cert':{'x':1},'cost':2000,'expires_at':int(time.time())+86400},{'sku':'G00b8acf0','name':'생수','unit':'u-b','grade':'B','cert':{'x':2},'cost':2200,'expires_at':int(time.time())+86400},{'sku':'G00b8acf0','name':'생수','unit':'u-exp','grade':'C','cert':{'x':3},'cost':2000,'expires_at':int(time.time())-1}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    rawsku=str(data.get('sku') or '').strip().lower(); grade=str(data.get('grade') or '').strip().upper()
    try: qty=int(data.get('qty') or data.get('quantity') or 1)
    except: qty=0
    if not rawsku:
        m=re.search(r'G[0-9A-Fa-f]+',text); rawsku=m.group(0).lower() if m else ''
    if not rawsku and any(x in text.lower() for x in ('생수','물','water')): rawsku='생수'
    gm=re.search(r'([ABC])\s*등급',text.upper()); grade=gm.group(1) if gm else grade
    qm=re.search(r'(\d+)\s*(?:개|병|병입)',text); qty=int(qm.group(1)) if qm else qty
    if not rawsku: return {'state':'rejected','reply':'상품명을 확인해 주세요.'}
    if qty<1 or qty>100: return {'state':'rejected','reply':'주문 수량을 확인해 주세요.'}
    now=int(time.time())
    def matches(u):
        ident=' '.join(str(u.get(k,'')) for k in ('sku','name','product_name')).lower()
        return rawsku in ident and (not grade or str(u.get('grade','')).upper()==grade) and float(u.get('expires_at',0))>now
    ms=[u for u in units if matches(u)]
    if len(ms)<qty: return {'state':'rejected','reply':'요청하신 재고가 부족합니다.'}
    u=ms[0]; g=str(u.get('grade','')).upper(); price={'C':2850,'B':3100,'A':3300}.get(g,0); cost=int(u.get('cost') or 0)
    if price<=cost: return {'state':'rejected','reply':'현재 수익성이 확인되지 않습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name','생수')} {g}등급 {qty}개, 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
