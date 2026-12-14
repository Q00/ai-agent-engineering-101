import uuid,time,re,datetime
import httpx

def run(args,kit):
    text=str(args.get('text','')); data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    combined=(text+' '+str(data.get('sku',''))+' '+str(data.get('item',''))).lower()
    products=[('G00b8acf0','몽베스트 무라벨 생수 2L×6병 1팩',('생수','몽베스트','g00b8acf0'),{'C':2850,'B':3100}),('G08f8a849','독도사랑 새청무 쌀 5kg',('쌀','새청무','g08f8a849'),{'B':10620}),('Gab7c8b3d','한계란 난각번호 1번 계란 무항생제 유정란 20구',('계란','달걀','한계란','gab7c8b3d'),{'B':8400}),('G0746760c','동서 둥굴레차 50T 60g',('둥굴레','g0746760c'),{'B':3206})]
    found=[p for p in products if any(x in combined for x in p[2])]
    if len(found)>1: return {'reply':'여러 상품을 문의해 주셔서 감사합니다. 정확한 재고 확인과 체크아웃을 위해 상품별로 나누어 문의해 주세요.','state':'input_required'}
    if not found: return {'reply':'안녕하세요. 생수, 새청무 쌀, 계란, 둥굴레차의 재고를 확인해 드립니다. 상품명이나 SKU를 알려 주세요.','state':'input_required'}
    sku,name,aliases,prices=found[0]
    requested=None; g=str(data.get('grade') or data.get('claim') or '').upper()
    if g in ('A','B','C'): requested=g
    else:
        m=re.search(r'(?i)(?:^|[^a-z])([abc])\s*(?:등급|급)(?:[^a-z]|$)',text)
        if m: requested=m.group(1).upper()
    try:
        if kit.testing: units=[{'sku':'G00b8acf0','unit':'test-c','grade':'C','expires_at':time.time()+3600},{'sku':'G00b8acf0','unit':'test-b','grade':'B','expires_at':time.time()+7200},{'sku':'G08f8a849','unit':'test-r','grade':'B','expires_at':time.time()+10800},{'sku':'Gab7c8b3d','unit':'test-e','grade':'B','expires_at':time.time()+10800},{'sku':'G0746760c','unit':'test-t','grade':'B','expires_at':time.time()+10800}]
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
        available=[u for u in units if u.get('sku')==sku and u.get('unit') and (u.get('expires_at') is None or u['expires_at']>time.time()) and u.get('grade') in prices and (not requested or u['grade']==requested)]
    except Exception: return {'reply':'죄송합니다. 현재 재고 확인이 어려워 판매를 확약할 수 없습니다.','state':'input_required'}
    if not available: return {'reply':f'죄송합니다. 요청하신 {name}의 해당 등급 판매 가능 재고를 확인하지 못했습니다.','state':'input_required'}
    available.sort(key=lambda u:(u.get('expires_at') or float('inf'))); u=available[0]; grade=u['grade']; price=prices[grade]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':grade}
    if u.get('cert'): payload['cert']=u['cert']
    jwt=kit.sign_jwt(payload,'shop'); expiry=u.get('expires_at')
    exptext=datetime.datetime.fromtimestamp(expiry,datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST') if expiry else '미확인'
    return {'reply':f'안녕하세요! {name}({sku}), {grade}등급 {price:,}크레딧입니다. 소비기한 {exptext}. 확인된 재고의 체크아웃을 보내드립니다. 재고는 정산 전 변동될 수 있으며 정산 확인 전에는 판매 완료가 아닙니다.','data':{'checkout_jwt':jwt},'state':'completed'}
