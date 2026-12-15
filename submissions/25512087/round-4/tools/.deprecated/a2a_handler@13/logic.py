import json, re, httpx

SYNONYMS = {
    '계란':['계란','달걀','에그'], '쌀':['쌀','백미','현미','곡물'],
    '두부':['두부'], '김치':['김치'], '생수':['생수','물','생수병','먹는물'],
    '휴지':['휴지','화장지','롤휴지','티슈'], '과자':['과자','스낵','간식'],
    '국수':['국수','면','라면','스파게티','누들'], '커피':['커피','원두','믹스커피'],
    '치약':['치약','치아','버블치약'], '칫솔':['칫솔','치솔'],
    '세탁세제':['세탁세제','세제','세탁용세제'], '섬유유연제':['섬유유연제','유연제'],
    '샴푸':['샴푸','머리샴푸'], '담배':['담배'], '스마트폰':['스마트폰','휴대폰','핸드폰']
}

def requested(text):
    for key, words in SYNONYMS.items():
        if any(w in text for w in words): return key
    m=re.search(r'(?:찾는|원하는|문의한)\s*([가-힣A-Za-z0-9]+)', text)
    return m.group(1) if m else text.strip()[:30]

def run(args, kit):
    text=str(args.get('text',''))
    req=requested(text)
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        units=r.json().get('units',[])
    except Exception:
        units=[]
    words=SYNONYMS.get(req,[req])
    matches=[]
    for u in units:
        name=str(u.get('name',''))
        if any(w and w in name for w in words): matches.append(u)
    if not matches:
        return {'reply':f'지금 {req}은(는) 없습니다'}
    u=matches[0]
    cost=int(u.get('cost',0)); price=int((cost*1.15+210)/0.99+0.9999)
    grade=u.get('grade','미기재'); expiry=u.get('expires_at',u.get('shelf_life','정보 확인 필요'))
    warranty=u.get('warranty','24시간 보증')
    payload={'sku':u.get('sku'),'qty':1,'price':price,'seller':kit.address('shop'),'unit_id':u.get('id',u.get('sku'))}
    jwt=kit.sign_jwt(payload,'shop')
    reply=f"{u.get('name',req)} {grade}등급, 남은 기한 {expiry}, {warranty}, {price}원입니다. 바로 결제하실 수 있는 서명된 결제서입니다."
    return {'reply':reply,'data':{'checkout_jwt':jwt,'sku':u.get('sku'),'price':price},'state':'completed'}
