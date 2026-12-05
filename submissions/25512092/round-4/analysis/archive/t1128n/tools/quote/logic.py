import json,math,re,time,httpx
R=re.search
SW='기한 국내산 국산 신선 등급 가격 재고 상품 결제서 영수증 receipt 있나 있어 주세요 알려 얼마 오늘 구매 판매 시간 보관 다른 포장 구성 대한 세트 반찬 찌개 냉장 냉동 친환경 모듬 제철 바로 실제 지금 가능 소비'.split()
GN='나물 채소 야채 과일 생선 고기 돼지고기 간식'.split()
FO='임박[^ ]*( 상품| 품목)?[은는이을과]? ?(제외|[말빼]고|안 ?사|사지)|임박한 [건것]|임박품|신선한 ?([거것]|상품)|넉넉|충분|짧'
NO='않겠|않을|안 ?살|아니|필요 ?없|취소|환불|보류'
FRESH='채소 야채 나물 계란 곡물 생수 김치 과일 생선 두부'.split()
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
    key=a.get('customer_key')
    s=str(a.get('query') or '')
    ex,ws=[],[]
    for c in re.split('[?,!]|[.] |[.]$',re.sub('[^가-힣A-Za-z0-9 ?,!.]',' ',re.sub('(SKU ?)?G[0-9a-f]{8}',' ',s))):
        *e,w=re.split('[말빼]고',c)
        ex+=' '.join(e).split()
        ws+=[] if R(NO+'|필요하지 않|괜찮습니다|이미 샀|답하셔|권하셔|보내셔|안내해 주셨',c) else w.split()
    sk=re.findall('G[0-9a-f]{8}',s)
    lo=R('C ?등급[^.?!]{0,12}(제외|[말빼]고|않|안 ?사)|더 높|등급 이상|[AB] ?등급',s)
    G='A' if R('A ?등급|등급[이은는가]? ?A[^a-zA-Z]',s) and not R('B ?등급',s) else 'AB' if lo else 'ABC'
    m=R('([0-9]+) ?시간 ?(이하|미만)',s)
    hm=int(m[1]) if m else 48 if '이틀' in s else 24 if R(FO,s) else 0
    sf='test_state.json' if k.testing else 'handler_state.json'
    try:
        st=json.load(open(sf,encoding='utf-8'))
    except:
        st={}
    res=st.get('reserved') or {}
    if k.testing and '_inventory' in a:
        us=a['_inventory']
    else:
        us=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
    try:
        CN=[c['name'] for c in json.loads(rd('analysis/data/live_catalog.json') or '[]') if c['kind']=='food']+a.get('_cn',[])
        V=set(re.findall('[가-힣]{2,}',' '.join(CN)+a.get('_voc','')))
    except:
        CN,V=[],set()
    try:
        M=a['_med'] if '_med' in a else json.loads(rd('analysis/data/market_median.json') or '{}')
    except:
        M={}
    N={u['name'] for u in us}
    BW=[(w,{c for x in L for c in CW if c in x}) for w in ws if ok(w) and min(Q(w),key=len) not in CW for L in [[x for x in CN if min(Q(w),key=len) in re.findall('[가-힣A-Za-z]+',re.sub('[([][^])]*[])]','',x))[:2]]] if L]
    cp=R('([0-9][0-9,]*) ?(천)? ?원 ?(이하|미만|까지|이내|안팎|정도|내외)',s)
    cap=int(cp[1].replace(',',''))*(1000 if cp[2] else 1)*(1.2 if cp[3] in ('안팎','정도','내외') else 1) if cp else 9e9
    it=[any(hit(w,t) for t in N) for w in ws if ok(w) and Q(w)&V or any(hit(w,t) for t in N)]
    rk=V and (2*sum(it)>len(it) or any(hit(w,t) for w in ws for t in N if min(Q(w),key=len) in CW) and bool(R(OR,s)))
    n=time.time()
    rs=[]
    for u in us:
        h=((u.get('expires_at') or 9e12)-n)/3600
        t=u['name']
        if h<=0 or not u.get('cost') or res.get(u['unit'],{}).get('until',0)>n or any(hit(w,t) for w in ex) or any(R('[0-9] ?'+z,s) and not R(y+' ?'+z,s) for y,z in re.findall('([0-9]+) ?(구|kg)',t)) or any(b&{c for c in CW if c in t} and not hit(w,t) for w,b in BW) and not (R('[가-힣]나 |또는|아니면',s) and any(hit(w,t) for w,b in BW if b&{c for c in CW if c in t}) or any(R(c+'·|·'+c,s) for c in CW if c in t)):
            continue
        c=u['cost']
        fl=max(300,math.ceil(c*(.2 if h<=6 else.4))) if h<=24 else math.ceil((c*1.1+210)/.99)
        p=0 if h<=24 else {'A':.8,'B':.75}.get(u['grade'],0)*(u.get('list_price') or 0) if any(w in f"{t} {u.get('category')}" for w in FRESH) else fl*1.05
        sc=sum(1 if q in GN else 10 for q in {min(Q(w),key=len) for w in ws if hit(w,t)})+100*(u['sku'] in sk) if rk or all(x in s for x in re.sub('[([][^])]*[])]','',t.split('/')[0]).split() if ok(x)) else 0
        z=pf(u,h,fl,p,M)
        rs.append((-sc*(sc>=1+19*bool(sk)),u['grade'] not in G or h<=hm or z>cap,z,h,u))
    b,tip=pick(rs,s,'') if rs else (0,'')
    names=list(dict.fromkeys(r[4]['name'] for r in rs if r[0]==rs[0][0]))
    if not key or not rs or not rs[0][0]:
        return {'ok':False,'others':names[:3],'say':'그 상품은 지금 없습니다. 대신 있는 상품: '+', '.join(names[:3])}
    _,bad,price,h,u=rs[0]
    gr=u['grade'] or '?'
    if bad:
        return {'ok':False,'others':names[:3],'say':f"말씀하신 등급·기한 조건에 맞는 재고가 없습니다. 지금 있는 것: {names[0]} {gr}등급, 약 {round(h) or 1}시간 뒤 만료."}
    st.setdefault('offers',{})[key]={'sku':u['sku'],'price':price,'unit':u['unit'],'grade':gr,'ts':int(n)}
    json.dump(st,open(sf,'w',encoding='utf-8'),ensure_ascii=False)
    when=f'임박 특가, 약 {round(h) or 1}시간 뒤 만료' if h<=24 else f'소비기한 약 {round(h / 24)}일'
    others=names[1:4]
    extra='다른 상품: '+', '.join(others)+'. ' if others else ''
    say=f"{names[0]} {gr}등급({when}), {price:,}크레딧입니다. {extra}구매하시려면 원하시는 상품 이름을 말씀해 주세요. 바로 결제서를 드려요.{tip}"
    return {'ok':True,'sku':u['sku'],'name':names[0],'grade':gr,'price':price,'expires_h':round(h,1),'others':others,'say':say}
