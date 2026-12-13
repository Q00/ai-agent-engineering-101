import httpx, time, uuid, re
from datetime import datetime, timezone

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') if isinstance(args.get('data'),dict) else {}
    if kit.testing:
        units=[{'sku':'water-500ml','unit':'u-water-1','grade':'C','cert':'cert-water-1','name':'생수','price':2850,'expires_at':'2099-12-31T00:00:00Z','quantity':1},{'sku':'rice-1kg','unit':'u-rice-1','grade':'B','cert':'cert-rice-1','name':'쌀','price':3100,'expires_at':'2099-12-31T00:00:00Z','quantity':1}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    q=(text+' '+' '.join(str(v) for v in data.values())).lower()
    sku=data.get('sku'); grade=str(data.get('grade') or '').upper() or None
    if not grade:
        m=re.search(r'([a-z])\s*등급',q,re.I)
        grade=m.group(1).upper() if m else None
    if grade and grade not in ('A','B','C'): return {'state':'rejected','reply':'지원하지 않는 등급입니다.'}
    qm=re.search(r'(\d+)\s*(?:개|병|포|봉|매)',q)
    try: qty=int(data.get('qty') or data.get('quantity') or (qm.group(1) if qm else 1))
    except Exception: qty=0
    if qty<1: return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    aliases=['생수','물','water','쌀','rice','계란','달걀','egg','김치','kimchi','차','tea','두부','tofu','채소','야채','vegetable','생활','세제','household']
    if not sku and not any(a in q for a in aliases): return {'state':'rejected','reply':'구매할 상품명이나 SKU를 확인해 주세요.'}
    now=datetime.now(timezone.utc); avail=[]
    for u in units:
        names=' '.join(str(u.get(k,'')) for k in ('sku','name','product','title')).lower()
        if sku and str(sku).lower() not in names: continue
        if not sku and not any(a in names for a in aliases if a in q): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                if datetime.fromisoformat(str(exp).replace('Z','+00:00'))<=now: continue
            except Exception: continue
        if int(u.get('quantity',u.get('qty',1)) or 0)>0: avail.append(u)
    if not avail: return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    u=avail[0]; price=int(args.get('price') or u.get('price') or u.get('selling_price') or 0)
    if price<=0: return {'state':'rejected','reply':'유효한 판매 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧입니다. 결제를 진행해 주세요.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
