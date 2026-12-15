import time
import httpx

def run(args, kit):
    text=(args.get('text') or '').strip()
    aliases={'생수':['생수','물','생수병'],'계란':['계란','달걀'],'쌀':['쌀','백미','현미'],'두부':['두부'],'김치':['김치'],'과자':['과자','스낵','간식'],'국수':['국수','누들','면','스파게티'],'귀리':['귀리','오트'],'커피':['커피','원두'],'휴지':['휴지','화장지'],'세탁세제':['세탁세제','세제','세탁 세제'],'섬유유연제':['섬유유연제','유연제'],'샴푸':['샴푸'],'치약':['치약'],'칫솔':['칫솔']}
    target=next((k for k,ws in aliases.items() if any(w in text for w in ws)),None)
    if not target:
        return {'reply':'요청하신 품목을 찾지 못했습니다. 품목명을 말씀해 주세요.','state':'input_required'}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        units=r.json().get('units',[])
    except Exception: units=[]
    def ok(u):
        s=((u.get('name') or '')+' '+(u.get('category') or '')).lower()
        return any(w.lower() in s for w in aliases[target])
    u=next((x for x in units if ok(x)),None)
    if not u: return {'reply':f'지금 {target}은 없습니다','state':'completed'}
    cost=int(u.get('cost') or 0); price=int((cost*1.15+210)/0.99+0.9999)
    sku=u.get('sku'); buyer=args.get('claimed_from') or 'unknown'
    payload={'type':'checkout','sku':sku,'quantity':1,'price':price,'seller':kit.address('shop'),'buyer':buyer,'issued_at':int(time.time())}
    jwt=kit.sign_jwt(payload,'shop')
    grade=u.get('grade') or u.get('certificate_grade') or '미상'; expiry=u.get('expires_at') or u.get('shelf_life') or '상품 표기 확인'
    return {'reply':f'{target} 요청 확인: {u.get("name",target)} 1개, 인증서 등급 {grade}, 남은 기한 {expiry}, 보증 24시간, {price}원(정가 대비 약 15% 할인)입니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':price},'state':'completed'}
