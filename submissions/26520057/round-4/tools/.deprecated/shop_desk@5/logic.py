import json,re,os,uuid,datetime,httpx

def run(args,kit):
    text=str(args.get('text','')); who=args.get('claimed_from','unknown')
    names=['생수','쌀 20kg','쌀 5kg','쌀','계란','라면','우유','스파게티','사과','배','콩나물','취나물','부추','두부','방울토마토','가자미','돼지고기 찌개용','돼지고기','보리차']
    requested=[n for n in names if n in text]
    skus=[s.lower() for s in re.findall(r'G[0-9A-Fa-f]{8}',text)]
    qty=1
    q=re.search(r'(\d+)\s*(?:개|팩|봉|병|포대|단|묶음)',text)
    if q: qty=int(q.group(1))
    budget=None
    b=re.search(r'예산\s*([0-9,]+)',text)
    if b: budget=int(b.group(1).replace(',',''))
    rows=[]
    try:
        rr=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5)
        data=rr.json()
        if isinstance(data,list): rows=data
        elif isinstance(data,dict):
            for k in ('inventory','items','stock','units'):
                if isinstance(data.get(k),list): rows=data[k]; break
    except Exception: pass
    def get(x,*ks):
        for k in ks:
            if x.get(k) is not None:return x[k]
        return None
    chosen=[]
    for x in rows:
        s=str(get(x,'sku','SKU') or '').lower(); n=str(get(x,'name','catalog_name','product_name') or '')
        if (s and s in skus) or any(a in n for a in requested): chosen.append(x)
    out=[]
    if chosen:
        for x in chosen:
            s=str(get(x,'sku','SKU') or '').lower(); n=str(get(x,'name','catalog_name','product_name') or next(iter(requested),'상품'))
            p=int(get(x,'price','list_price') or 2800); grade=get(x,'grade','current_grade') or 'A'
            stock=get(x,'quantity','stock') or 1
            take=min(qty,int(stock));
            if budget is not None: take=min(take,budget//p)
            if take<1: continue
            cert=get(x,'certificate','cert'); exp=get(x,'expires_at')
            if isinstance(cert,dict): exp=cert.get('expires_at',exp)
            shelf='확인 필요'
            if exp:
                try:shelf=f"{max(0,(datetime.datetime.fromisoformat(str(exp).replace('Z','+00:00'))-datetime.datetime.now(datetime.timezone.utc)).days)}일 남음"
                except: shelf=str(exp)
            out.append(f'{n} {s}, {grade}등급, 소비기한 {shelf}, {p:,}크레딧, 보증 72시간입니다. {take}개 합계 {p*take:,}크레딧입니다.')
            for i in range(take):
                payload={'id':kit.name,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':s,'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':int(datetime.datetime.now().timestamp()),'unit':get(x,'unit','unit_id') or i,'cert':cert,'claim':grade,'warranty_hours':72}
                out.append('checkout_jwt: '+kit.sign_jwt(payload,'shop'))
    if not out:
        label=requested[0] if requested else (skus[0] if skus else '상품')
        os.makedirs('logs',exist_ok=True)
        with open('logs/wanted.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'from':who,'asked':text},ensure_ascii=False)+'\n')
        out.append(f'{label}은(는) 현재 보유하지 않습니다.')
    os.makedirs('logs',exist_ok=True)
    with open('logs/customers.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'who':who,'asked':text,'reply':' '.join(out[:1])},ensure_ascii=False)+'\n')
    return {'reply':'\n'.join(out),'state':'completed'}
