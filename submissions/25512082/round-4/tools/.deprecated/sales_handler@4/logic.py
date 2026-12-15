import json, hashlib, os, re, time
from pathlib import Path

def _read(name, default):
    try: return json.loads(Path(name).read_text())
    except Exception: return default

def _query(args):
    d=args.get('data') or {}; q=dict(d) if isinstance(d,dict) else {}
    if isinstance(q.get('order'),dict):
        for k,v in q['order'].items(): q.setdefault(k,v)
    t=args.get('text','')
    for k,pat in [('sku',r'(?:sku|상품)\s*[:=]\s*([A-Za-z0-9_-]+)'),('grade',r'(?:grade|등급)\s*[:=]\s*([ABC])')]:
        if k not in q:
            m=re.search(pat,t,re.I)
            if m:q[k]=m.group(1)
    return q

def _find(xs,sku,grade,unit=None):
    for x in xs if isinstance(xs,list) else []:
        if isinstance(x,dict) and x.get('sku',x.get('item'))==sku and str(x.get('grade'))==str(grade) and (unit is None or x.get('unit') in (None,unit)): return x

def run(args,kit):
    q=_query(args); sku=q.get('sku',q.get('item')); grade=q.get('grade'); unit=q.get('unit')
    try: qty=int(q.get('qty',q.get('quantity',1))); price=int(q.get('price'))
    except: return {'reply':'SKU, 등급, 수량, 가격을 정확히 입력해 주세요.','state':'input_required'}
    if not sku or not grade or qty!=1 or not q.get('confirm',q.get('confirmed',False)): return {'reply':'상품, 등급, 수량 1개, 가격, 구매확정을 모두 명시해 주세요.','state':'input_required'}
    card=_read('card.json',{}); products=card.get('products',[]) if isinstance(card,dict) else []
    inv=_read('inventory.json',_read('stock.json',[])); inv=inv.get('items',inv.get('inventory',[])) if isinstance(inv,dict) else inv
    cp=_find(products,sku,grade,unit); iv=_find(inv,sku,grade,unit)
    if not cp or not iv:return {'reply':'상품 또는 등급을 찾을 수 없습니다.','state':'rejected'}
    if price!=int(cp.get('price')):return {'reply':'카드 등록 가격과 일치하지 않습니다.','state':'rejected'}
    if int(iv.get('quantity',iv.get('qty',0)))<qty:return {'reply':'재고가 부족합니다.','state':'rejected'}
    cost=int(iv.get('cost',iv.get('unit_cost',0))); net=price-price//100-210-cost
    if net<=0:return {'reply':'비용 반영 후 순이익이 없습니다.','state':'rejected'}
    old=_read('offers.json',{}); rows=old if isinstance(old,list) else old.get('offers',[]) if isinstance(old,dict) else []
    if any(isinstance(x,dict) and x.get('sku',x.get('item'))==sku and str(x.get('grade'))==str(grade) and not x.get('settled') and not x.get('cancelled') for x in rows): return {'reply':'동일 상품의 미정산 예약이 있습니다.','state':'rejected'}
    if not kit.testing and os.environ.get('ALLOW_SALES_HANDLER_ISSUE')!='1': return {'reply':'운영자 독립 검토 전 신규 발급이 중지되어 있습니다.','state':'rejected'}
    payload={'id':hashlib.sha256((str(args.get('task_id',''))+sku+str(time.time_ns())).encode()).hexdigest()[:24],'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id',''),'currency':'credits','iat':int(time.time()),'unit':unit or iv.get('unit'),'claim':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':'구매 조건 확인 완료. 원본 결제 JWT를 전달합니다.','data':{'checkout_jwt':jwt,'sha256':hashlib.sha256(jwt.encode()).hexdigest(),'item':sku,'grade':grade,'price':price},'state':'completed'}
