import httpx,re,time,uuid

def run(args,kit):
    text=str(args.get('text',''))
    j=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
    rows=[]
    def walk(x,base=None):
        if isinstance(x,list):
            for y in x: walk(y,base)
        elif isinstance(x,dict):
            p=x.get('product') if isinstance(x.get('product'),dict) else {}
            def get(*ks):
                for k in ks:
                    for q in (x,p,base or {}):
                        if isinstance(q,dict) and q.get(k) not in (None,'',[]): return q[k]
                return ''
            sku=str(get('sku','item','code')); name=str(get('product_name','name','title')) or sku
            cat=str(get('category','categories','type')); grade=str(get('grade','claim','condition','quality'))
            unit=str(get('unit_id','unit','id','unitId')); cert=get('cert','certificate'); raw=get('list_price','listPrice','price','list')
            try: lp=int(raw)
            except: lp=0
            if sku or name or unit: rows.append((sku,name,cat,grade,unit,cert,lp))
            for k,v in x.items():
                if isinstance(v,(dict,list)) and k!='product': walk(v,x)
    base=j.get('inventory',j.get('items',j.get('units',j))) if isinstance(j,dict) else j
    walk(base)
    seen=set(); rows=[r for r in rows if not ((r[0],r[4],r[1]) in seen or seen.add((r[0],r[4],r[1])))]
    words=lambda s:set(re.findall(r'[가-힣]{2,}',str(s)))
    hit=[]
    for r in rows:
        sku,name,cat,grade,unit,cert,lp=r
        if (sku and sku in text) or words(name)&words(text) or words(re.split(r'[/ >]',cat)[-1])&words(text): hit.append(r)
    if not hit:
        cats=[]
        for r in rows:
            if r[2] and r[2] not in cats: cats.append(r[2])
        return {'reply':'현재 보유 카테고리: '+', '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    sku,name,cat,grade,unit,cert,lp=hit[0]; sale=max(300,int(lp*.6)); floor=max(300,int(lp*.35))
    if re.search(r'구매|살게|결제|체크아웃|checkout|사겠습니다|주세요|진행',text,re.I):
        amount=sale; m=re.search(r'(?:가격|금액)\s*[: ]?(\d+)',text)
        if m: amount=max(floor,min(sale,int(m.group(1))))
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(amount),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'{name} {grade} 등급 closing sale {amount} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f'{name} {grade} 등급 {sum(r[0]==sku for r in rows)}개 보유, closing sale {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','state':'completed'}