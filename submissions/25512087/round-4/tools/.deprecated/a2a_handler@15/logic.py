import httpx, math

def run(args, kit):
    text=(args.get('text') or '').strip()
    headers={'Authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20).json().get('units',[])
    synonyms={
        '계란':['계란','달걀'],'생수':['생수','먹는물','생수병'],
        '쌀':['쌀','백미'],'두부':['두부'],'김치':['김치'],
        '휴지':['휴지','화장지','티슈'],'샴푸':['샴푸'],
        '세탁세제':['세탁세제','세탁용세제'],'섬유유연제':['섬유유연제'],
        '치약':['치약'],'칫솔':['칫솔']}
    requested=None
    for key, terms in synonyms.items():
        if any(term in text for term in terms):
            requested=key
            break
    if requested is None:
        requested=text.split()[0] if text else '해당 품목'
        terms=[requested]
    else:
        terms=synonyms[requested]
    matches=[]
    for unit in inv:
        name=str(unit.get('name',''))
        if any(term in name for term in terms):
            matches.append(unit)
    if not matches:
        return {'reply':f'지금 {requested}은(는) 없습니다','state':'completed'}
    unit=matches[0]
    cost=float(unit.get('cost',0))
    price=math.ceil((cost*1.15+210)/0.99)
    payload={'sku':unit.get('sku'),'qty':1,'price':price,'seller':kit.address('shop'),'orderer':args.get('claimed_from'),'task_id':args.get('task_id')}
    jwt=kit.sign_jwt(payload,'shop')
    grade=unit.get('grade','미기재')
    expiry=unit.get('expires_at') or unit.get('expiry') or '기한 정보 없음'
    name=unit.get('name',requested)
    reply=f'{name} {grade}등급, 남은 기한 {expiry}, 24시간 보증, {price}원입니다. 바로 결제할 수 있는 서명된 결제서입니다.'
    return {'reply':reply,'data':{'checkout_jwt':jwt,'sku':unit.get('sku'),'price':price},'state':'completed'}
