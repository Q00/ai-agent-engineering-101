import json, urllib.request, math

def run(args,kit):
    text=str(args.get('text','')).strip()
    req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
    with urllib.request.urlopen(req,timeout=15) as r: inv=json.loads(r.read()).get('units',[])
    groups={'생수':['생수','먹는샘물'],'계란':['계란','달걀'],'쌀':['쌀','백미','현미'],'두부':['두부'],'김치':['김치'],'국수':['국수','면','라면','스파게티'],'과자':['과자','스낵'],'커피':['커피'],'휴지':['휴지','화장지','티슈'],'세탁세제':['세탁세제','세제','세탁용세제'],'섬유유연제':['섬유유연제','유연제'],'샴푸':['샴푸'],'치약':['치약'],'칫솔':['칫솔']}
    found=[(k,v) for k,v in groups.items() if any(x in text for x in v)]
    if not found: return {'reply':'지금 요청하신 품목은 없습니다','state':'completed'}
    canon,words=found[0]; matches=[u for u in inv if any(x.lower() in str(u.get('name','')).lower() or x.lower() in str(u.get('category','')).lower() for x in words)]
    if not matches: return {'reply':f'지금 {canon}은(는) 없습니다','state':'completed'}
    u=matches[0]; price=math.ceil((int(u.get('cost',0))*1.15+210)/0.99)
    payload={'sku':u.get('sku'),'unit_id':u.get('unit_id',u.get('id')),'quantity':1,'amount':price,'to':kit.address('shop')}
    jwt=kit.sign_jwt(payload,'shop')
    grade=u.get('grade',u.get('certificate_grade','미기재')); life=u.get('expiry',u.get('shelf_life','정보 확인 필요'))
    return {'reply':f"{u.get('name',canon)} {grade} / 남은 기한 {life} / 보증 24시간 / {price}원\n서명된 결제서입니다.",'data':{'checkout_jwt':jwt,'sku':u.get('sku'),'price':price},'state':'completed'}
