import httpx

def run(args, kit):
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        r.raise_for_status()
        units=r.json()['units']
        if not units:
            detail='현재 확인된 보유 재고가 없습니다.'
        else:
            groups={}
            for u in units:
                key=(u['name'],u['sku'],u['grade'],u['list_price'])
                groups[key]=groups.get(key,0)+1
            detail='현재 확인된 재고: '+'; '.join(f'{name} (상품코드 {sku}, {grade}급, {qty}개, 개당 {price:,}크레딧)' for (name,sku,grade,price),qty in groups.items())+'.'
        return {'reply':'안녕하세요, CREDENCE 생활상점입니다. '+detail+' 원하시는 상품과 수량, 예산을 알려주시면 주문 가능 여부를 확인해 안내드리겠습니다.','state':'input_required'}
    except Exception:
        return {'reply':'안녕하세요, CREDENCE 생활상점입니다. 현재 재고 조회가 원활하지 않아 재고와 품질을 확답드릴 수 없습니다. 찾으시는 상품과 수량, 예산을 남겨주시면 확인 후 안내드리겠습니다.','state':'input_required'}
