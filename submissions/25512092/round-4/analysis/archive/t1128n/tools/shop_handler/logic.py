import json,math,re,time,uuid,httpx
R=re.search
SW='기한 국내산 국산 신선 등급 가격 재고 상품 결제서 영수증 receipt 있나 있어 주세요 알려 얼마 오늘 구매 판매 시간 보관 다른 포장 구성 대한 세트 반찬 찌개 냉장 냉동 친환경 모듬 제철 바로 실제 지금 가능 소비'.split()
GN='나물 채소 야채 과일 생선 고기 돼지고기 간식'.split()
FR='채소 야채 나물 계란 곡물 생수 김치 과일 생선 두부'.split()
NO='않겠|않을|안 ?살|아니|필요 ?없|취소|환불|보류'
FO='임박[^ ]*( 상품| 품목)?[은는이을과]? ?(제외|[말빼]고|안 ?사|사지)|임박한 [건것]|임박품|신선한 ?([거것]|상품)|넉넉|충분|짧'
DC='할인|임박|싼 ?[거것]|저렴|떨이|특가|땡처리|싸게'
K1='쌀 떡 꿀 귤 굴 김'.split()
CW=GN+K1+'계란 두부 우유 두유 김치 생수 커피 라면 요거트 국수'.split()
OR='이나 |[가-힣]나 |또는|아니면|·|/|이랑|하고 '
RJ=FO+'|C ?등급[^.?!]{0,12}(제외|[말빼]고|않|안 ?사)|임박[^.?!]{0,12}(않|안 ?사|싫)'
def pick(rs,s,hs):
    w=R(DC,s) and not R(RJ,s)
    k=min(rs,key=lambda r:r[:3])[4]['sku']
    rs.sort(key=lambda r:(r[4]['sku']!=k,r[0],r[1],r[3]<=24 and not w,r[2]))
    b=rs[0]
    im=[r for r in rs if r[4]['sku']==b[4]['sku'] and r[3]<=24 and not r[1]]
    return b,f" 임박 특가 {im[0][2]:,}원도 있어요(남은 {round(im[0][3]) or 1}시간)." if b[3]>24 and im and not R(RJ,s+' '+hs) else ''
def rd(f):
    try:
        return open(f,encoding='utf-8').read()
    except:
        return ''
def ok(w):
    return (w[1:] or w in K1) and w[0]>'9' and not any(x in w for x in SW)
def Q(w):
    return {w,re.sub('(이나|으로|이랑|[은는이가을를와과나도만의로랑요])$','',w)}
def hit(w,t):
    return ok(w) and any(x.endswith(q) for x in re.findall('[가-힣A-Za-z]+',t) for q in Q(w) if q[1:] or q in K1)
def pf(u,h,fl,q,M):
    p=max(fl,round(q))
    try:
        c=M.get('C:'+u['sku'])
        if u['grade']=='C' and 24<h<=72 and c[1]>2:
            return max(300,min(p,round(c[0]*.97)))
        m,n=M[u['sku']]
        if h>24 and u['grade'] in ('A','B') and n>4:
            return max(fl,math.ceil((u['cost']+210)/.99+300),round(m*(1 if u['grade']=='A' else.97)))
    except:
        pass
    return p
def run(a,k):
    s=a.get('text') or ''
    ck=a.get('claimed_from') or ''
    fs=['test_state.json','test_ledger.jsonl'] if k.testing else ['handler_state.json','ledger.jsonl']
    n=int(time.time())
    rec={'ts':n,'customer_key':ck,'text':s}
    def log(**x):
        open(fs[1],'a').write(json.dumps(dict(rec,**x))+chr(10))
        return {'defer':True}
    st=json.loads(rd(fs[0]) or '{}')
    rv={x:v for x,v in st.get('reserved',{}).items() if v['until']>n}
    st['reserved']={x:v for x,v in rv.items() if v.get('ck')!=ck}
    cl=re.split('[?,!]|[.] |[.]$',re.sub('[^가-힣A-Za-z0-9 ?,!.]',' ',re.sub('(SKU ?)?G[0-9a-f]{8}',' ',s)))
    if not ck or any(R(NO,c) and not R('전에|없는|않은|안 되|않으면|없으면|면 |엉뚱|다른|임박|낮은|어도',c) for c in cl):
        json.dump(st,open(fs[0],'w'))
        return log(result='defer_stop')
    us=a.get('_inventory') or httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
    try:
        CN=[c['name'] for c in json.loads(rd('analysis/data/live_catalog.json') or '[]') if c['kind']=='food']+a.get('_cn',[])
        V=set(re.findall('[가-힣]{2,}',' '.join(CN)+a.get('_voc','')))
        assert V
    except:
        return log(result='defer_catalog')
    try:
        M=a['_med'] if '_med' in a else json.loads(rd('analysis/data/market_median.json') or '{}')
    except:
        M={}
    ex,ws=[],[]
    for c in cl:
        *e,w=re.split('[말빼]고',c)
        ex+=' '.join(e).split()
        ws+=[] if R(NO+'|필요하지 않|괜찮습니다|이미 샀|답하셔|권하셔|보내셔|안내해 주셨',c) else w.split()
    N={u['name'] for u in us}
    BW=[(w,{c for x in L for c in CW if c in x}) for w in ws if ok(w) and min(Q(w),key=len) not in CW for L in [[x for x in CN if min(Q(w),key=len) in re.findall('[가-힣A-Za-z]+',re.sub('[([][^])]*[])]','',x))[:2]]] if L]
    cp=R('([0-9][0-9,]*) ?(천)? ?원 ?(이하|미만|까지|이내|안팎|정도|내외)',s)
    cap=int(cp[1].replace(',',''))*(1000 if cp[2] else 1)*(1.2 if cp[3] in ('안팎','정도','내외') else 1) if cp else 9e9
    it=[any(hit(w,t) for t in N) for w in ws if ok(w) and Q(w)&V or any(hit(w,t) for t in N)]
    rk=2*sum(it)>len(it) or any(hit(w,t) for w in ws for t in N if min(Q(w),key=len) in CW) and bool(R(OR,s))
    sk=re.findall('G[0-9a-f]{8}',s)
    lo=R('C ?등급[^.?!]{0,12}(제외|[말빼]고|않|안 ?사)|더 높|등급 이상|[AB] ?등급',s)
    G='A' if R('A ?등급|등급[이은는가]? ?A[^a-zA-Z]',s) and not R('B ?등급',s) else 'AB' if lo else 'ABC'
    m=R('([0-9]+) ?시간 ?(이하|미만)',s)
    hm=int(m[1]) if m else 48 if '이틀' in s else 24 if R(FO,s) else 0
    rs=[]
    for u in us:
        h=((u.get('expires_at') or 9e12)-n)/3600
        t=u['name']
        sc=sum(1 if q in GN else 10 for q in {min(Q(w),key=len) for w in ws if hit(w,t)})+100*(u['sku'] in sk)
        if h<=0 or u['unit'] in st['reserved'] or any(hit(w,t) for w in ex) or sc<1+19*bool(sk) or any(R('[0-9] ?'+z,s) and not R(y+' ?'+z,s) for y,z in re.findall('([0-9]+) ?(구|kg)',t)) or any(b&{c for c in CW if c in t} and not hit(w,t) for w,b in BW) and not (R('[가-힣]나 |또는|아니면',s) and any(hit(w,t) for w,b in BW if b&{c for c in CW if c in t}) or any(R(c+'·|·'+c,s) for c in CW if c in t)) or not (rk or all(x in s for x in re.sub('[([][^])]*[])]','',t.split('/')[0]).split() if ok(x))):
            continue
        fl=max(300,math.ceil(u['cost']*(.2 if h<=6 else.4))) if h<=24 else math.ceil((u['cost']*1.1+210)/.99)
        q=0 if h<=24 else {'A':.8,'B':.75}.get(u['grade'],0)*u['list_price'] if any(w in f"{t} {u.get('category')}" for w in FR) else fl*1.05
        z=pf(u,h,fl,q,M)
        rs.append((-sc,u['grade'] not in G or h<=hm or z>cap,z,h,u))
    if not rs:
        return log(result='defer_nomatch')
    (_,bad,pr,h,u),tip=pick(rs,s,' '.join(str(x.get('them','')) for x in a.get('history') or []))
    rec['sku']=u['sku']
    if bad:
        return log(result='defer_cond')
    jwt=([v['jwt'] for v in rv.values() if v.get('ck')==ck and v['sku']==u['sku']] or [0])[0]
    if jwt:
        log(result='checkout_reused')
        say='보낸 결제서 그대로예요.'
    else:
        jwt=k.sign_jwt({'id':uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':pr,'task':uuid.uuid4().hex,'currency':'credits','iat':n,'unit':u['unit'],'claim':u['grade']},'shop')
        st['reserved'][u['unit']]={'ck':ck,'until':n+600,'sku':u['sku'],'jwt':jwt}
        json.dump(st,open(fs[0],'w'))
        log(unit=u['unit'],price=pr,jwt=jwt,result='checkout_issued')
        say=f"{u['grade']}등급({round(h) or 1}시간 뒤 만료) {pr:,}크레딧, 결제서 보내요.{tip}"
    return {'reply':f"{u['name']} {say}",'data':{'checkout_jwt':jwt},'state':'input_required'}
