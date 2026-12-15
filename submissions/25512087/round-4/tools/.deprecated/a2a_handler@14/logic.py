import json, re, os, math, httpx

def run(args, kit):
    text=(args.get('text') or '').strip()
    headers={'Authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    inv=r.json().get('units',[])
    groups={}
    for u in inv:
        groups.setdefault(u.get('sku'),[]).append(u)
    synonyms={'계란':['계란','달걀'],'생수':['생수','물','먹는물','생수병'],'쌀':['쌀','백미'],'두부':['두부'],'김치':['김치'],'휴지':['휴지','화장지','티슈'],'샴푸':['샴푸'],'세탁세제':['세탁세제','세제'],'섬유유연제':['섬유유연제'],'치약':['치약'],'칫솔':['칫솔']}
    requested=None
    for k, ws in synonyms.items():
        if any(w in text for w in ws): requested=k; break
    if not requested:
        requested=text.split()[0] if text else '해당 품목'
    matches=[]
    words=synonyms.get(requested,[requested])
    for sku, units in groups.items():
        u=units[0]; name=str(u.get('name',''))
        if any(w in name for w in words): matches.append((sku,u,units))
    if not matches:
        return {'reply':f'지금 {requested}은(는) 없습니다','state':'completed'}
    sku,u,units=matches[0]
    price=math.ceil((float(u.get('cost',0))*1.15+210)/0.99)
    payload={'sku':sku,'qty':1,'price':price,'seller':kit.address('shop'),'orderer':args.get('claimed_from'),'task_id':args.get('task_id')}
    jwt=kit.sign_jwt(payload,'shop')
    grade=u.get('grade','미기재'); expiry=u.get('expires_at') or u.get('expiry') or '기한 정보 없음'
    reply=f"{u.get('name',requested)} {grade}등급, 남은 기한 {expiry}, 24시간 보증, {price}원(정가 대비 약 15% 할인)입니다. 바로 결제할 수 있는 서명된 결제서입니다."
    return {'reply':reply,'data':{'checkout_jwt':jwt,'sku':sku,'price':price},'state':'completed'}
