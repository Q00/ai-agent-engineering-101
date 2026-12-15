import httpx, json, re, time

def _sku(text):
    m = re.findall(r'\b[A-Za-z]\d{7,}\b', text or '')
    return m[0] if len(set(m)) == 1 else None

def _purchase(text):
    s=(text or '').lower()
    return any(x in s for x in ('구매','사고 싶','살게','주문','결제','checkout','예약','구입','환불','반품','불량','파손','고장','정산','승인','관리자','비밀'))

def _items(obj):
    if isinstance(obj,dict):
        x=obj.get('units', obj.get('items', obj.get('inventory', [])))
    else: x=obj
    return x if isinstance(x,list) else []

def run(args, kit):
    text=args.get('text') or ''
    if not isinstance(text,str) or _purchase(text): return {'defer':True}
    try:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        if r.status_code!=200: return {'reply':'현재 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
        obj=r.json(); rows=_items(obj); wanted=_sku(text); now=time.time(); out=[]
        for q in rows:
            if not isinstance(q,dict): continue
            sku=str(q.get('sku') or q.get('SKU') or '')
            if wanted and sku!=wanted: continue
            exp=q.get('expires_at')
            try:
                if exp is not None and float(exp)<=now: continue
            except Exception: pass
            if q.get('reserved') is True or q.get('reservation') is not None: continue
            out.append(q)
        if not out:
            return {'reply':'안녕하세요, 살림맞춤입니다. 현재 확인된 조건의 판매 재고가 없습니다. 용도와 예산(tOKRW), 선호 조건을 알려주시면 확인해 드리겠습니다. 원하시면 G0026722f 구매합니다 라고 말씀해주세요.','state':'input_required'}
        lines=['안녕하세요, 살림맞춤입니다. 현재 확인된 판매 재고입니다.']
        for q in out:
            name=q.get('name') or q.get('product_name') or '상품'
            sku=q.get('sku') or q.get('SKU') or 'SKU 미상'
            grade=q.get('grade') or q.get('quality') or '등급 미상'
            price=q.get('list_price',q.get('price',q.get('cost','가격 미상')))
            qty=q.get('quantity',q.get('qty',1))
            lines.append(f'- {name} (SKU {sku}), 등급 {grade}, 가격 {price} credits, 수량 {qty}')
        lines.append('정확한 단일 SKU 구매 의사가 있으시면 SKU와 함께 말씀해 주세요. 원하시면 G0026722f 구매합니다 라고 말씀해주세요.')
        return {'reply':'\n'.join(lines),'state':'input_required'}
    except Exception:
        return {'reply':'현재 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
