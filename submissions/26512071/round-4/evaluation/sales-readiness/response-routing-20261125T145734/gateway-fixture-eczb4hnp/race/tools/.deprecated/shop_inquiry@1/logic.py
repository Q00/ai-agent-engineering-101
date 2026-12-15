import httpx

def run(args, kit):
    text = args.get('text') or ''
    if not isinstance(text, str):
        return {'defer':True}
    lowered = text.lower()
    if any(w in lowered for w in ('환불','반품','불량','파손','고장','complaint','refund','return','broken','결제','정산','checkout','주문','비밀','승인','관리자')):
        return {'defer':True}
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=10)
        if r.status_code != 200:
            return {'defer':True}
        inv = r.json()
        if not isinstance(inv.get('units'), list) or inv['units']:
            return {'defer':True}
    except Exception:
        return {'defer':True}
    return {'reply':'안녕하세요, 살림맞춤입니다. 현재 확인된 판매 재고가 없습니다. 찾으시는 상품의 용도와 예산(tOKRW), 선호 조건을 알려주시면 재고가 생겼을 때 확인해 보겠습니다.','state':'input_required'}
