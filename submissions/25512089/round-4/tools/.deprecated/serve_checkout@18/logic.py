import httpx, time, uuid, math
ALIASES={'생수':'water','물':'water','water':'water','쌀':'rice','rice':'rice','계란':'eggs','달걀':'eggs','eggs':'eggs','김치':'kimchi','kimchi':'kimchi','차':'tea','tea':'tea','채소':'vegetables','vegetables':'vegetables','두부':'tofu','tofu':'tofu'}
def run(args, kit):
    requested=str(args.get('item') or args.get('sku') or '').strip().lower()
    if not requested: return {'state':'rejected','reply':'상품명이나 SKU를 알려 주세요.'}
    if kit.testing:
        units=[{'sku':'water_c','unit':'u-test-1','grade':'C','cert':'cert-test','name':'생수','cost':2400,'supplied_at':int(time.time())-3600}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    alias=ALIASES.get(requested,requested); chosen=None
    for u in units:
        vals=[str(u.get(k,'' )).lower() for k in ('sku','name','product','item','unit')]
        if requested in vals or alias in vals or any(alias==ALIASES.get(v,v) for v in vals): chosen=u; break
    if not chosen: return {'state':'rejected','reply':'요청하신 상품은 현재 재고가 없습니다.'}
    cost=chosen.get('cost',chosen.get('unit_cost',chosen.get('acquisition_cost')))
    if cost is None: return {'state':'rejected','reply':'원가 정보가 확인되지 않아 주문을 진행할 수 없습니다.'}
    age=max(0,int(time.time())-int(chosen.get('supplied_at',int(time.time()))))/3600
    safe=int(math.ceil((float(cost)+float(cost)*0.005*age+max(100,float(cost)*0.05)+210)/0.99))
    price=int(args.get('price',safe))
    if price<safe: return {'state':'rejected','reply':f'최소 가격은 {safe} 크레딧입니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':chosen['unit'],'claim':chosen['grade'],'cert':chosen['cert']}
    return {'state':'completed','reply':f"{chosen.get('name',chosen['sku'])} {chosen['grade']} 상품의 가격은 {price} 크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
