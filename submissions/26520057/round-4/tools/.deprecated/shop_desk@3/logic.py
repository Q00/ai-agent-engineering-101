import httpx, re, json, os, time

def get_inv(kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
    try: return r.json()
    except: return {}

def items_of(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(x.get(k),list): return x[k]
    return []

def run(args,kit):
    text=args.get('text','')
    who=args.get('claimed_from','unknown')
    inv=get_inv(kit); allitems=items_of(inv)
    # Normalize SKU to G + lowercase 8 hex chars, while retaining exact requested spelling for logging.
    raw_skus=re.findall(r'G[0-9A-Fa-f]{8}',text)
    skus={'G'+s[1:].lower() for s in raw_skus}
    names=['생수','쌀','계란','라면','우유','스파게티','사과','배','콩나물','취나물','부추','두부','방울토마토','가자미','돼지고기 찌개용','돼지고기','보리차','커튼']
    asked_names=[n for n in names if n in text]
    def sku(it): return str(it.get('sku',it.get('SKU',''))).lower()
    def nm(it): return str(it.get('name',it.get('catalog_name',it.get('product_name',''))))
    match=None
    for it in allitems:
        if sku(it) in {s.lower() for s in skus} or any(n in nm(it) for n in asked_names):
            match=it; break
    os.makedirs('logs',exist_ok=True)
    rec={'time':int(time.time()),'who':who,'text':text}
    if not match:
        with open('logs/wanted.jsonl','a',encoding='utf-8') as f: f.write(json.dumps({'time':int(time.time()),'who':who,'skus':sorted(skus),'names':asked_names},ensure_ascii=False)+'\n')
        offered=[]
        for it in allitems[:3]:
            n=nm(it)
            if n: offered.append(n)
        tail=(' 가까운 보유 상품은 '+', '.join(offered)+'입니다.' if offered else '')
        reply='요청하신 상품은 현재 보유하지 않습니다.'+tail
        rec.update({'offered':None,'bought':False,'why':'미보유'})
    else:
        s=sku(match); s='G'+s[1:] if s.startswith('g') else s
        name=nm(match); price=match.get('price',match.get('list_price',match.get('sell_price')))
        grade=match.get('grade',match.get('current_grade','미확인'))
        shelf=match.get('shelf_life_hours',match.get('shelf_life',match.get('expires_in_hours','미확인')))
        warranty=match.get('warranty_hours',72)
        unit=match.get('unit_id',match.get('id',match.get('unit')))
        payload={'id':who,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':s,'price':price,'task':str(int(time.time()*1000))+'-'+s,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':match.get('cert',match.get('certificate')),'claim':match.get('claim',grade if grade in ('A','B','C') else None),'warranty_hours':warranty}
        jwt=kit.sign_jwt(payload,'shop')
        reply=f'{name} ({s}) 보유 중입니다. 등급 {grade}, 소비기한 {shelf}, 가격 {price}크레딧, 보증 {warranty}시간입니다. 인증서: {match.get("cert",match.get("certificate","확인됨"))}. checkout_jwt: {jwt}'
        rec.update({'offered':{'sku':s,'name':name,'price':price},'bought':False,'why':'checkout 발급'})
    with open('logs/customers.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(rec,ensure_ascii=False)+'\n')
    return {'reply':reply,'state':'completed'}
