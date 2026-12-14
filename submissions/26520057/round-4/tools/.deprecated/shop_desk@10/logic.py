import json,re,os,time,math,httpx
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','checkout','국내산','가정용'}
def pr(u):
    c=float(u.get('cost') or 0); return int(math.ceil((c*1.12+210)/0.99/100)*100)
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); os.makedirs('logs',exist_ok=True)
    try:
        us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    except Exception:
        us=[]
    sk={'G'+s[1:].lower() for s in re.findall(r'(?i)G[0-9a-f]{8}',t)}
    ws=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in STOP]
    hit=[u for u in us if u['sku'] in sk] or [u for u in us if any(w in u['name'] for w in ws)]
    if not hit:
        open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'skus':sorted(sk)},ensure_ascii=False)+'\n')
        have=', '.join(sorted({u['name'][:18]+' '+format(pr(u),',') for u in us})[:3])
        return {'reply':'죄송합니다, 찾으시는 상품은 지금 없습니다.'+(' 지금 있는 것: '+have+'.' if have else ''),'state':'completed'}
    s=hit[0]['sku']; g=[u for u in hit if u['sku']==s]; p=pr(g[0])
    m=re.search(r'(\d+)\s*(개|팩|봉|병|박스|포대)',t); n=min(int(m.group(1)) if m else 1,len(g))
    b=re.search(r'예산\D*([\d,]+)',t); bud=int(b.group(1).replace(',','')) if b else 0
    if bud: n=max(1,min(n,bud//p))
    js=[]
    for u in g[:n]:
        k=u['unit']+'-'+str(int(time.time()*1000))
        js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
    u=g[0]; d=int((float(u.get('expires_at') or 0)-time.time())//86400)
    r=f"{u['name']} ({s}) {n}개 드릴게요. 개당 {p:,}크레딧, 합계 {p*n:,}크레딧, 지금 {u.get('grade')}등급"+(f", 소비기한 {d}일 남음" if u.get('expires_at') else '')+(f", 예산 {bud:,}원 안입니다" if bud and p*n<=bud else '')+'.\n'+'\n'.join('checkout_jwt: '+j for j in js)
    open('logs/customers.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'sku':s,'n':n,'price':p},ensure_ascii=False)+'\n')
    return {'reply':r,'data':{'checkout_jwt':js[0],'checkout_jwts':js},'state':'completed'}
