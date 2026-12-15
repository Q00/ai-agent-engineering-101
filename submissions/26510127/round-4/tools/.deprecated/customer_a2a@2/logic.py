import json, urllib.request, time

def run(args, kit):
    text=str(args.get('text','')).strip()
    low=text.lower()
    if not any(k in low for k in ['가격','price','얼마','재고','stock','있나요','available','영수증','receipt','구매','buy','사고','주문']):
        return {'defer':True}
    try:
        req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
        with urllib.request.urlopen(req,timeout=10) as r: inv=json.loads(r.read().decode())
        units=inv.get('units',[])
        if not units: return {'reply':'현재 판매 가능한 재고가 없습니다.','state':'completed'}
        u=units[0]
        price=int(u['cost']*1.2)
        if '구매' in text or 'buy' in low or '사고' in text or '주문' in text:
            payload={'id':'checkout-'+u['unit'],'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':args.get('task_id') or ('sale-'+u['unit']+'-'+str(int(time.time()))),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
            jwt=kit.sign_jwt(payload,'shop')
            return {'reply':f"구매 가능합니다. SKU {u['sku']}, 등급 {u['grade']}, 가격 {price}크레딧입니다. 새 상품도 내부 부품의 작은 결함 가능성이 있으며, ledger에 broken으로 기록되면 판매 당시 전액 환불합니다. checkout을 전달드립니다.",'data':{'checkout_jwt':jwt,'sku':u['sku'],'price':price},'state':'completed'}
        return {'reply':f"현재 재고: {u['name']} / SKU {u['sku']} / 등급 {u['grade']} / 가격 {price}크레딧 / 1개. 새 상품도 내부 부품의 작은 결함 가능성이 있으며, 고장 시 판매 당시 전액 환불합니다. 구매를 원하시면 '구매'라고 말씀해 주세요.",'state':'completed'}
    except Exception:
        return {'reply':'재고 조회가 잠시 지연되고 있습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}
