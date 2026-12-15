import json, httpx

def run(args,kit):
    text=args.get('text','')
    try:
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
        units=inv.get('units',[])
    except Exception:
        units=[]
    if not units:
        reply='문의 주셔서 감사합니다. 현재 재고가 없습니다. 재입고가 열리면 수요를 확인해 소량으로 들여오겠습니다.'
    else:
        lines=[]
        for u in units:
            lines.append(f"{u.get('name',u.get('sku'))}: {u.get('grade','등급 확인중')}등급, 재고 1개")
        reply='현재 재고입니다: '+'; '.join(lines)+'. 가격은 상품별로 문의해 주세요. 주문 전 재고를 다시 확인하겠습니다.'
    return {'reply':reply,'state':'completed'}
