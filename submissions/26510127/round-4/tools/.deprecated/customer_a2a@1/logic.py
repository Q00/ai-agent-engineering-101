import json, urllib.request

def run(args, kit):
    text=str(args.get('text','')).strip().lower()
    keys=['가격','price','얼마','cost','재고','stock','있나요','available','영수증','receipt','구매','buy']
    if not any(k in text for k in keys):
        return {'defer':True}
    try:
        req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
        with urllib.request.urlopen(req,timeout=10) as r:
            inv=json.loads(r.read().decode())
        units=inv.get('units',[])
        if not units:
            return {'reply':'현재 판매 가능한 재고가 없습니다. 재입고 후 실제 원가·등급·가격을 안내드리겠습니다.','state':'completed'}
        lines=[]
        for u in units:
            lines.append(f"{u.get('name',u.get('sku'))} (SKU {u.get('sku')}): 등급 {u.get('grade')}, 원가 {u.get('cost')}크레딧, 재고 1개")
        return {'reply':'현재 재고입니다.\n'+'\n'.join(lines)+'\n판매 전 실제 등급을 고지하며, 새 상품도 내부 부품 결함 가능성이 있고 고장 시 결제 전액을 환불합니다.','state':'completed'}
    except Exception:
        return {'reply':'재고 조회가 잠시 지연되고 있습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}
