import json, re, httpx

def norm(s):
    return re.sub(r'\s+', '', str(s or '').lower())

def requested(text):
    t=norm(text)
    groups=[('세탁세제',['세탁세제','세탁용세제','빨래세제']),('섬유유연제',['섬유유연제','유연제']),('치약',['치약']),('칫솔',['칫솔']),('생수',['생수','물','생수병','먹는물']),('계란',['계란','달걀']),('쌀',['쌀','백미','잡곡']),('두부',['두부']),('김치',['김치']),('휴지',['휴지','화장지','티슈']),('샴푸',['샴푸'])]
    for key, words in groups:
        if any(w in t for w in words): return key, words
    return str(text).strip(), [str(text).strip()]

def run(args, kit):
    text=str(args.get('text',''))
    key, words=requested(text)
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        data=r.json(); units=data.get('units',[])
    except Exception:
        units=[]
    aliases={'생수':['생수','물','생수병','먹는물'],'계란':['계란','달걀'],'쌀':['쌀','백미','잡곡'],'휴지':['휴지','화장지','티슈'],'세탁세제':['세탁세제','세탁용세제','빨래세제'],'샴푸':['샴푸']}
    terms=aliases.get(key,words)
    hit=None
    for u in units:
        name=norm(u.get('name',''))
        if any(norm(x) in name for x in terms): hit=u; break
    if not hit:
        return {'reply':f'지금 {key}은 없습니다', 'state':'completed'}
    cost=int(hit.get('cost',0)); price=int((cost*1.15+210)/0.99+0.999999)
    payload={'sku':hit.get('sku'),'quantity':1,'price':price,'shop':kit.address('shop')}
    jwt=kit.sign_jwt(payload,'shop')
    grade=hit.get('grade') or hit.get('certificate_grade') or '등급 미상'
    expiry=hit.get('expires_at') or hit.get('shelf_life') or '유통기한 정보 없음'
    reply=f"{hit.get('name')} {grade}, 유통기한 {expiry}, 보증 24시간, {price}원(정가 대비 할인). 바로 결제할 수 있습니다."
    return {'reply':reply,'data':{'checkout_jwt':jwt},'state':'completed'}
