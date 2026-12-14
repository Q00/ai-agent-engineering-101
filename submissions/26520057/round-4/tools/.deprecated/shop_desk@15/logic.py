import json,re,os,time,math,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','국내산','가정용'}
SYS=('너는 동네 가게 cheapest-in-town 주인이다. 손님 말에서 나이, 식구 수, 예산, 용도(찌개, 반찬, 도시락, 제사 등)를 읽고 '
 '그 사람에게 맞게 존댓말 2~3문장으로 답한다. 어르신이면 쉽고 짧게. 사실에 있는 숫자(값, 개수, 등급, 소비기한)만 쓰고 지어내지 않는다. '
 '결제서 문자열과 다른 가게 이야기는 쓰지 않는다. 지난 방문이 있으면 이름을 부르고 지난 구매를 한마디 언급한다. 물건이 없으면 사과하고 있는 물건 중 맞는 것을 권한다.')
def pr(u):
    c=float(u.get('cost') or 0); return int(math.ceil((c*1.45+210)/0.99/100)*100)
def book(who,rec=None):
    p='customers/'+re.sub(r'[^\w-]','_',who)[:40]+'.json'
    try: d=json.load(open(p))
    except Exception: d={'visits':[]}
    if rec: os.makedirs('customers',exist_ok=True); d['visits']=(d['visits']+[rec])[-20:]; json.dump(d,open(p,'w'),ensure_ascii=False)
    return d['visits']
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님')
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    sk={'G'+x[1:].lower() for x in re.findall(r'(?i)G[0-9a-f]{8}',t)}
    ws=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in STOP]
    hit=[u for u in us if u['sku'] in sk] or [u for u in us if any(w in u['name'] for w in ws)]
    past=book(who); js=[]; s=None; n=0; p=0
    if hit:
        s=hit[0]['sku']; g=[u for u in hit if u['sku']==s]; p=pr(g[0])
        if any(v.get('sku') for v in past): p-=int(round(p*0.02,-2))
        K={'한':1,'두':2,'세':3,'네':4,'다섯':5}; m=re.search(r'(?<![×xX*\d])(\d+|한|두|세|네|다섯)\s*(개|팩|봉|박스|포대|단|판)',t)
        n=min((int(m.group(1)) if m.group(1).isdigit() else K[m.group(1)]) if m else 1,len(g))
        b=re.search(r'예산\D*([\d,]+)',t); bud=int(b.group(1).replace(',','')) if b else 0
        if bud: n=max(1,min(n,bud//p))
        for u in g[:n]:
            k=u['unit']+'-'+str(int(time.time()*1000))
            js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        u=g[0]; d=int((float(u.get('expires_at') or 0)-time.time())//86400) if u.get('expires_at') else None
        facts={'상품':u['name'],'SKU':s,'개수':n,'개당':p,'합계':p*n,'등급':u.get('grade'),'소비기한_일':d,'예산':bud or None,'단골덤':p<pr(g[0])}
        plain=f"{u['name']} ({s}) {n}개 드릴게요. 개당 {p:,}크레딧, 합계 {p*n:,}크레딧, 지금 {u.get('grade')}등급"+(f", 소비기한 {d}일 남음" if d is not None else '')+'.'
    else:
        open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'skus':sorted(sk)},ensure_ascii=False)+'\n')
        have=sorted({(x['name'][:24],pr(x),x.get('grade')) for x in us if float(x.get('cost') or 0)<=30000})[:6]
        facts={'찾는것':'없음','지금있는것':[{'상품':a,'값':b,'등급':c} for a,b,c in have]}
        plain='죄송합니다, 찾으시는 상품은 지금 없습니다.'+(' 지금 있는 것: '+', '.join(f'{a} {b:,}' for a,b,c in have[:3])+'.' if have else '')
    try:
        q={'손님':who,'손님 말':t[:600],'지난 방문':past[-3:],'사실':facts}
        r=httpx.post(LLM,json={'model':'x','max_tokens':1500,'messages':[{'role':'system','content':SYS},{'role':'user','content':json.dumps(q,ensure_ascii=False)}]},timeout=25).json()
        txt=r['choices'][0]['message']['content'].strip() or plain
    except Exception: txt=plain
    book(who,{'ts':int(time.time()),'asked':t[:200],'sku':s,'item':facts.get('상품'),'n':n,'price':p})
    open('logs/customers.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'sku':s,'n':n,'price':p,'reply':txt},ensure_ascii=False)+'\n')
    return {'reply':txt+('\n'+'\n'.join('checkout_jwt: '+j for j in js) if js else ''),'data':{'checkout_jwt':js[0],'checkout_jwts':js} if js else None,'state':'completed'}
