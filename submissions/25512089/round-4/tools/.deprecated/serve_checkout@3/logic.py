import uuid, time
import httpx

def run(args, kit):
    text=str(args.get('text',''))
    sku='G00b8acf0'
    if not any(x in text for x in ['생수','몽베스트',sku]):
        return {'reply':'안녕하세요. 몽베스트 무라벨 생수 2L×6병 상품을 취급합니다. 상품명을 포함해 문의해 주세요.','state':'input_required'}
    try:
        if kit.testing:
            units=[{'sku':sku,'grade':'C'}]
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
            r.raise_for_status()
            units=r.json()['units']
        available=[u for u in units if u.get('sku')==sku and (u.get('expires_at') is None or u['expires_at']>time.time())]
    except Exception:
        return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 판매를 확약하기 어렵습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
    if not available:
        return {'reply':'죄송합니다. 현재 확인되는 생수 재고가 없습니다. 다시 문의해 주시면 재고를 확인하겠습니다.','state':'input_required'}
    grades={}
    for u in available:
        g=str(u.get('grade') or '미확인')
        grades[g]=grades.get(g,0)+1
    details=', '.join(f'{g}등급 {n}개' for g,n in sorted(grades.items()))
    price=5400
    task='task-'+(args.get('task_id') or uuid.uuid4().hex)
    payload={'shop':kit.name,'item':sku,'price':price,'task':task}
    receipt=dict(payload,sig_seller=kit.sign(payload,'shop'))
    return {'reply':f'안녕하세요! 몽베스트 무라벨 생수 2L×6병 1팩은 5,400크레딧입니다. 현재 확인된 재고는 {details}입니다. 재고와 등급은 정산 전 변동될 수 있으며 특정 등급 배정은 보장하기 어렵습니다. 서명 영수증으로 체크아웃해 주세요. 정산 확인 전에는 판매 완료가 아닙니다.','data':{'receipt':receipt,'sku':sku,'price':price,'shop_url':kit.shop_url},'state':'completed'}