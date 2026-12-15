import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status()
    b=r.json(); rows=b.get('inventory',b.get('items',b if isinstance(b,list) else []))
    if isinstance(rows,dict): rows=rows.get('items',rows.get('inventory',[]))
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    ms=[]
    for x in rows:
        sku=str(v(x,'sku','item','product_sku') or '')
        name=str(v(x,'product_name','name','product') or '')
        cat=str(v(x,'category','category_name') or '')
        last=re.split(r'[/\\>]',cat)[-1]
        if (sku and sku in text) or (ws(name)|ws(last)) & ws(text): ms.append(x)
    if not ms:
        cats=[]
        for x in rows:
            c=str(v(x,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    groups={}
    for x in ms: groups.setdefault(str(v(x,'sku','item','product_sku') or ''),[]).append(x)
    lines=[]
    for sku,it in groups.items():
        x=it[0]; name=str(v(x,'product_name','name','product') or sku); grade=str(v(x,'grade','claim','condition') or '미상'); raw=v(x,'list_price','price','msrp')
        sale=max(300,int(int(raw)*.60))
        lines.append(f'{name} {len(it)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {raw} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
    agree=bool(re.search(r'(살게|사고\s*싶|구매|결제|checkout|주문|동의|사겠습니다|살래)',text,re.I))
    if not agree:return {'reply':'마감 정리 세일입니다. '+' '.join(lines),'state':'input_required'}
    x=next(iter(groups.values()))[0]; sku=str(v(x,'sku','item','product_sku') or ''); raw=v(x,'list_price','price','msrp'); sale=max(300,int(int(raw)*.60))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(v(x,'unit','unit_id','id') or ''),'cert':v(x,'cert','certificate'),'claim':v(x,'grade','claim','condition') or '미상','warranty_hours':72,'private':True}
    return {'reply':'결제용 checkout을 준비했습니다. '+' '.join(lines),'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
