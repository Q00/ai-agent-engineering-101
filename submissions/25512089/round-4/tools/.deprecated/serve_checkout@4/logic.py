import uuid,time
import httpx

def run(args,kit):
    text=str(args.get('text',''))
    sku='G00b8acf0'
    if not any(x in text for x in ['생수','몽베스트',sku]):
        return {'reply':'안녕하세요. 몽베스트 무라벨 생수 2L×6병을 취급합니다. 상품명으로 문의해 주세요.','state':'input_required'}
    try:
        if kit.testing:
            units=[{'sku':sku,'unit':'test-unit','grade':'C','expires_at':time.time()+3600}]
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
            r.raise_for_status(); units=r.json()['units']
        available=[u for u in units if u.get('sku')==sku and u.get('unit') and (u.get('expires_at') is None or u['expires_at']>time.time()) and u.get('grade') in ('B','C')]
    except Exception:
        return {'reply':'죄송합니다. 현재 재고 확인이 어려워 판매를 확약할 수 없습니다.','state':'input_required'}
    if not available:
        return {'reply':'죄송합니다. 현재 판매 가능한 생수 재고를 확인하지 못했습니다.','state':'input_required'}
    available.sort(key=lambda u:(0 if u['grade']=='C' else 1,u.get('expires_at') or float('inf')))
    u=available[0]; grade=u['grade']; price=3500 if grade=='C' else 4200
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':grade}
    if u.get('cert'): payload['cert']=u['cert']
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':f'안녕하세요! 몽베스트 무라벨 생수 2L×6병 1팩, {grade}등급 {price:,}크레딧입니다. 확인된 재고에 대한 체크아웃을 보내드립니다. 재고는 정산 전 변동될 수 있으며 정산 확인 전에는 판매 완료가 아닙니다.','data':{'checkout_jwt':jwt},'state':'completed'}
