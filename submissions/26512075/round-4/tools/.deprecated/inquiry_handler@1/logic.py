import httpx

def run(args,kit):
    d=args.get('data') or {}
    if not isinstance(d,dict): d={}
    sku=d.get('sku') or d.get('item')
    qty=d.get('qty',d.get('quantity'))
    if not isinstance(sku,str) or not sku or isinstance(qty,bool) or not isinstance(qty,int) or qty<1:
        return {'reply':'문의 감사합니다. 상품명 또는 SKU와 수량, 희망 상태·유효기간, 결제 및 정산 경로를 알려주세요. 구매자 유형과 경로는 검증 후 확인합니다.','state':'input_required'}
    try:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); inv=r.json()
        if not isinstance(inv.get('units'),list): raise ValueError('inventory')
    except Exception:
        return {'reply':'현재 재고를 확인할 수 없어 가격과 거래 확정을 보류합니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
    units=[u for u in inv['units'] if u.get('sku')==sku]
    if len(units)<qty:
        return {'reply':'문의하신 SKU와 수량에 대해 현재 판매 가능 재고가 부족합니다. 다른 상품이나 수량을 알려주세요.','state':'input_required'}
    return {'defer':True}