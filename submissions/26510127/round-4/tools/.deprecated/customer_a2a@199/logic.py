import httpx, re, time, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    raw=r.json()
    if isinstance(raw,list): units=raw
    elif isinstance(raw,dict): units=raw.get('inventory',raw.get('items',raw.get('units',[])))
    else: units=[]
    units=[u for u in units if isinstance(u,dict) and u.get('in_stock',u.get('available',True)) not in (False,0)]
    groups={}
    for u in units: groups.setdefault(str(u.get('sku','')),[]).append(u)
    matches=[]
    words=set(re.findall(r'[가-힣]{2,}',text))
    for sku,us in groups.items():
        u=us[0]; name=str(u.get('product_name',u.get('name',sku))); cat=str(u.get('category',u.get('category_name',''))).replace('>','/').split('/')[-1]
        terms=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
        if sku in text or words & terms: matches.append((sku,us,name))
    if not matches:
        cats=sorted(set(str(u.get('category',u.get('category_name','상품'))) for u in units))
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 판매 가능한 상품이 없습니다.','state':'completed'}
    sku,us,name=matches[0]
    us=sorted(us,key=lambda u:{'A+':0,'A':1,'B':2,'C':3}.get(str(u.get('grade',u.get('condition',''))),9))
    u=us[0]; grade=str(u.get('grade',u.get('condition',u.get('quality','미상'))))
    lp=int(float(u.get('list_price',u.get('price',u.get('retail_price',0)))))
    sale=max(300,int(lp*.6)); floor=max(300,int(lp*.35))
    agree=bool(re.search(r'checkout|구매|살게|사겠|결제|동의|진행',text,re.I))
    m=re.search(r'[0-9][0-9,]*\s*(?:credits|크레딧)',text,re.I)
    price=int(re.sub(r'[^0-9]','',m.group(0))) if m else sale
    if agree and price>=floor:
        unit=str(u.get('unit_id',u.get('unit',u.get('id',''))))
        cert=u.get('cert',u.get('certificate'))
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':'sale-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'{name} {grade} {price} credits로 체크아웃합니다. 마감 정리 세일이며, 새 상품도 내부 부품 불량 가능성이 조금 있고 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    if agree: return {'reply':f'마감 정리 세일 최소 결제가는 {floor} credits입니다.','state':'input_required'}
    return {'reply':f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일가는 {sale} credits입니다(정가 {lp} credits 기준). 새 상품도 내부 부품 불량 가능성이 조금 있고, 고장 시 전액 환불합니다.','state':'input_required'}