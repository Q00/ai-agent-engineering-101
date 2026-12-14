import json,re,os,time,math,httpx
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','checkout','국내산','가정용'}
def pr(u):
    c=float(u.get('cost') or 0)
    return int(math.ceil((c*1.45+210)/0.99/100)*100)
def run(args,kit):
    t=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    os.makedirs('logs',exist_ok=True)
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
    us=r.json().get('units') or []
    sk={'G'+s[1:].lower() for s in re.findall(r'(?i)G[0-9a-f]{8}',t)}
    ws=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in STOP]
    hit=[u for u in us if str(u.get('sku','')).lower() in sk] or [u for u in us if any(w in str(u.get('name','')) for w in ws)]
    if not hit:
        with open('logs/wanted.jsonl','a') as f:
            f.write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'skus':sorted(sk)},ensure_ascii=False)+'\n')
        have=', '.join(sorted({u.get('name','')+' '+format(pr(u),',') for u in us})[:3])
        return {'reply':'죄송합니다, 찾으시는 상품은 지금 없습니다.'+(' 지금 있는 것: '+have+'.' if have else ''),'state':'completed'}
    s=hit[0]['sku']
    g=[u for u in hit if u.get('sku')==s]
    p=pr(g[0])
    m=re.search(r'(\d+)\s*(개|팩|봉|병|박스|포대)',t)
    n=min(int(m.group(1)) if m else 1,len(g))
    b=re.search(r'예산\D*([\d,]+)',t)
    bud=int(b.group(1).replace(',','')) if b else 0
    if bud: n=max(1,min(n,bud//p))
    js=[]
    for u in g[:n]:
        k=u['unit']+'-'+str(int(time.time()*1000))
        js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
    u=g[0]
    ex=u.get('expires_at')
    d=int((float(ex)-time.time())//86400) if ex else None
    r=f"{u.get('name')} ({s}) {n}개 드릴게요. 개당 {p:,}크레딧, 합계 {p*n:,}크레딧, 지금 {u.get('grade')}등급"
    if d is not None: r+=f", 소비기한 {d}일 남음"
    if bud and p*n<=bud: r+=f", 예산 {bud:,}원 안입니다"
    r+='입니다.\n'+'\n'.join('checkout_jwt: '+j for j in js)
    with open('logs/customers.jsonl','a') as f:
        f.write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'sku':s,'n':n,'price':p},ensure_ascii=False)+'\n')
    return {'reply':r,'data':{'checkout_jwt':js[0],'checkout_jwts':js},'state':'completed'}
