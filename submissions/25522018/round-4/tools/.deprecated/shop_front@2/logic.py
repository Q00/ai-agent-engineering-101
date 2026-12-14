import json
import httpx

def run(args, kit):
    if not isinstance(args, dict):
        return {'reply':'요청 형식이 올바르지 않습니다. 상품명 또는 SKU와 수량을 알려 주세요.','state':'input_required'}
    if args.get('save_steps') is True:
        with open('notes.md','a',encoding='utf-8') as f:
            f.write('\n- 다음 단계: 실제 재고 단위 스키마와 가격 정책을 검증하고, 명시적 승인 및 안전장치를 갖춘 checkout을 구현·시험한다. 구매나 결제는 별도 승인 전 실행하지 않는다.\n')
        return {'saved':True}
    if args.get('publish') is True:
        card={'name':'Raksmey A2A Shop','description':'Reliable shopping assistance in Korean and English. Ask about an item, quantity and budget; availability and final prices must be confirmed.','version':'2.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'Shopping assistance','description':'Product enquiries and availability checks','tags':['shopping']}]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
        return {'published':True}
    data=args.get('data')
    if data is None: data={}
    if not isinstance(data,dict):
        return {'reply':'요청 데이터 형식이 올바르지 않습니다. 상품명 또는 SKU와 수량을 알려 주세요.','state':'input_required'}
    product=data.get('sku',data.get('product'))
    qty=data.get('quantity',data.get('qty'))
    if not isinstance(product,str) or not product.strip():
        return {'reply':'어떤 상품을 찾으시나요? 상품명 또는 SKU와 필요한 수량을 알려 주세요.','state':'input_required'}
    if isinstance(qty,bool) or not isinstance(qty,int) or qty<1:
        return {'reply':'필요한 수량을 1 이상의 정수로 알려 주세요.','state':'input_required'}
    try:
        response=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        response.raise_for_status()
        body=response.json()
        units=body.get('units')
        if not isinstance(units,list) or any(not isinstance(u,dict) or not isinstance(u.get('sku'),str) for u in units): raise ValueError('invalid inventory')
        matches=[u for u in units if u['sku'].casefold()==product.strip().casefold()]
    except Exception:
        return {'reply':'현재 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
    count=len(matches)
    if count<qty:
        return {'reply':'요청하신 상품의 확인된 재고는 현재 %d개이며, 요청 수량 %d개를 충족하지 못합니다. 가격과 입고는 확인되지 않았습니다.'%(count,qty),'data':{'sku':product.strip(),'available_units':count,'requested_quantity':qty},'state':'completed'}
    return {'reply':'요청하신 SKU의 재고 %d개가 확인되어 요청 수량 %d개를 충족합니다. 가격과 구매 가능 여부는 별도 확인이 필요하며, 재고는 변경될 수 있습니다.'%(count,qty),'data':{'sku':product.strip(),'available_units':count,'requested_quantity':qty},'state':'completed'}
