import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv if isinstance(inv,list) else [])
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku') or '')
        name=str(val(u,'product_name','name','product') or '')
        cat=str(val(u,'category','category_name') or '')
        catlast=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or (words(name)|words(catlast)) & words(text): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    u=sorted(matches,key=lambda x: {'A':0,'B':1,'C':2}.get(str(val(x,'grade','claim') or 'C'),9))[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'product_name','name','product') or sku)
    grade=str(val(u,'grade','claim') or '미기재')
    lp=int(val(u,'list_price','price','list') or 0)
    sale=max(300, int(lp*0.60))
    count=sum(1 for x in units if str(val(x,'sku','item','product_sku'))==sku)
    unitid=str(val(u,'unit_id','unit','id'))
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|동의)',text,re.I))
    reply=f'마감 정리 세일입니다! {name}({sku}) {count}개, 등급 {grade}, 정가 {lp} credits 기준 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    out={'reply':reply,'state':'completed'}
    if agree:
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unitid,'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':grade,'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
