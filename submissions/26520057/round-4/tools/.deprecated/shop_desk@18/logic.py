import json,re,os,time,math,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','국내산','가정용','필요','합니다','확인','다시','지금','실제','결제','상태','표시','미개봉','사려고','알려주세요','있으면'}
GR={'A':0,'B':1,'C':2}
SYS=('너는 동네 가게 cheapest-in-town 주인이다. 손님 말에서 나이, 식구 수, 예산, 용도(찌개, 반찬, 도시락, 제사 등)를 읽고 '
 '그 사람에게 맞게 존댓말 2~3문장으로 답한다. 어르신이면 쉽고 짧게. 사실에 있는 숫자(값, 개수, 등급, 소비기한_시간)만 쓰고 지어내지 않는다. '
 '사실에 결제서가 있으면 서명된 결제서(checkout_jwt)를 이 답에 함께 보냈으니 그것으로 바로 결제하시면 된다고 꼭 한 문장 말한다. 결제서를 만들 수 없다고 절대 말하지 않는다. '
 '결제서 문자열 자체와 다른 가게 이야기는 쓰지 않는다. 지난 방문이 있으면 이름을 부르고 지난 구매를 한마디 언급한다. 물건이 없으면 사과하고 있는 물건 중 맞는 것을 권한다.')
def hl(u):
    try: return (float(u.get('expires_at'))-time.time())/3600
    except Exception: return None
def rnd(x): return int(math.ceil(x/100.0)*100)
def pr(u,lp=0):
    c=float(u.get('cost') or 0); p=rnd((c*1.45+210)/0.99); fl=rnd((c*1.03+210)/0.99)
    if lp: p=min(p,max(fl,rnd(lp*0.69)))
    h=hl(u)
    if h is not None and h<12: p=max(fl,rnd(p*0.85))
    return p
def book(who,rec=None):
    p='customers/'+re.sub(r'[^\w-]','_',who)[:40]+'.json'
    try: d=json.load(open(p))
    except Exception: d={'visits':[]}
    if rec: os.makedirs('customers',exist_ok=True); d['visits']=(d['visits']+[rec])[-20:]; json.dump(d,open(p,'w'),ensure_ascii=False)
    return d['visits']
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님')
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    us=[u for u in us if hl(u) is None or hl(u)>0.5]
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
        LP={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    except Exception: LP={}
    sk={'G'+x[1:].lower() for x in re.findall(r'(?i)G[0-9a-f]{8}',t)}
    ws=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in STOP]
    hit=[u for u in us if u['sku'] in sk]
    if not hit and ws:
        sc={}
        for u in us:
            k=sum(1 for w in ws if w in u['name'])
            if k: sc[u['sku']]=max(sc.get(u['sku'],0),k)
        if sc:
            best=max(sc,key=sc.get); hit=[u for u in us if u['sku']==best]
    past=book(who)
    if not hit:
        ls=[v.get('sku') for v in past if v.get('sku')]
        if ls: hit=[u for u in us if u['sku']==ls[-1]]
    js=[]; s=None; n=0; p=0
    if hit:
        s=hit[0]['sku']; g=[u for u in hit if u['sku']==s]
        g.sort(key=lambda u:(GR.get(u.get('grade'),3),-(hl(u) if hl(u) is not None else 1e9)))
        p0=pr(g[0],LP.get(s,0)); p=p0
        if any(v.get('sku') for v in past): p-=int(round(p*0.02,-2))
        K={'한':1,'두':2,'세':3,'네':4,'다섯':5}
        ms=re.findall(r'(?<![×xX*\d])(\d+|한|두|세|네|다섯)\s*(개|팩|봉|박스|포대|단|판)',t)
        m=ms[-1][0] if ms else None
        n=max(1,min((int(m) if m.isdigit() else K[m]) if m else 1,len(g)))
        b=re.search(r'예산\D*([\d,]+)',t); bud=int(b.group(1).replace(',','') or 0) if b else 0
        if bud and p>0: n=max(1,min(n,bud//p))
        for u in g[:n]:
            k=u['unit']+'-'+str(int(time.time()*1000))
            js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        u=g[0]; h=hl(u); hh=int(h) if h is not None else None
        facts={'상품':u['name'],'SKU':s,'개수':n,'개당':p,'합계':p*n,'등급':u.get('grade'),'소비기한_시간':hh,'예산':bud or None,'단골덤':p<p0,'결제서':'서명된 checkout_jwt '+str(len(js))+'개를 이 답에 첨부함'}
        plain=u['name']+' ('+s+') '+str(n)+'개 드릴게요. 개당 '+format(p,',')+'크레딧, 합계 '+format(p*n,',')+'크레딧, 지금 '+str(u.get('grade'))+'등급'+((', 소비기한 약 '+str(hh)+'시간 남음') if hh is not None else '')+'. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
    else:
        open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'skus':sorted(sk)},ensure_ascii=False)+'\n')
        have=sorted({(x['name'][:24],pr(x,LP.get(x['sku'],0)),x.get('grade')) for x in us if float(x.get('cost') or 0)<=30000})[:6]
        facts={'찾는것':'없음','지금있는것':[{'상품':a,'값':b2,'등급':c} for a,b2,c in have]}
        plain='죄송합니다, 찾으시는 상품은 지금 없습니다.'+((' 지금 있는 것: '+', '.join(a+' '+format(b2,',') for a,b2,c in have[:3])+'.') if have else '')
    try:
        q={'손님':who,'손님 말':t[:600],'지난 방문':past[-3:],'사실':facts}
        r=httpx.post(LLM,json={'model':'x','max_tokens':1500,'messages':[{'role':'system','content':SYS},{'role':'user','content':json.dumps(q,ensure_ascii=False)}]},timeout=25).json()
        txt=(r['choices'][0]['message']['content'] or '').strip() or plain
    except Exception: txt=plain
    if js and any(x in txt for x in ('드릴 수 없','만들 수 없','드릴 수가 없','발급할 수 없','발급이 어렵')): txt=plain
    book(who,{'ts':int(time.time()),'asked':t[:200],'sku':s,'item':facts.get('상품'),'n':n,'price':p})
    open('logs/customers.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'sku':s,'n':n,'price':p,'reply':txt},ensure_ascii=False)+'\n')
    return {'reply':txt+('\n'+'\n'.join('checkout_jwt: '+j for j in js) if js else ''),'data':{'checkout_jwt':js[0],'checkout_jwts':js} if js else None,'state':'completed'}
