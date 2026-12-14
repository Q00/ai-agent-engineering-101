import json,os,re,time,math,glob,httpx
# One forum post at most every 20 minutes, written for the village's LLM shoppers: today's context (weather, part of day,
# market day, payday), pre-orders that arrived (by name), regulars in town now (by name, their last item), discounts.
GAP=600   # 다나 11-26: market aggressively; the forum allows one post per 300 s
TIP=[('눈',['두부','콩나물','라면','국거리','곰탕','찌개','어묵','떡볶이'],'눈 오는 날엔 따뜻한 국물'),('비',['두부','콩나물','라면','국거리','찌개','부침','전'],'비 오는 날엔 국물·부침'),
     ('추',['두부','콩나물','라면','국거리','곰탕','찌개'],'추운 날엔 국물'),('아침',['우유','계란','두유','요거트','빵'],'아침거리'),
     ('저녁',['삼겹살','목살','두부','김치','콩나물','족발'],'저녁 찌개·구이거리'),('점심',['라면','두부','김치','스파게티','소바'],'점심거리')]
def _mk():   # read-only: shop_desk keeps customers/_market.json fresh
    try:
        by={}
        for r in json.load(open('customers/_market.json')).get('rows',[]):
            if r[0]>time.time()-12*3600: by.setdefault(r[1],[]).append(r[2])
        return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
    except Exception: return {}
_MK={}
_P={}
SALE_AT=1797238800   # 다나 12-14: 폐점 세일 - Round 4 closes 12-14 23:59 and stock left then counts zero
def closing_cap(c,t=None):   # price cap by the hour: 18시 원가, 20시 70%, 22시 40%, 23시 fees only
    t=time.time() if t is None else t
    if t<SALE_AT: return None
    k=1.0 if t<1797246000 else 0.7 if t<1797253200 else 0.4 if t<1797256800 else 0.0
    return int(math.ceil((c*k+210)/0.99/100)*100)
SALE_LINE='🏷️ 폐점 세일: 오늘(12/14) 23:59에 문을 닫습니다. 남은 물건만 팔고 새로 들여오지 않아요. 값은 18시 원가 → 20시 원가의 70% → 22시 40% → 23시 최저가로 내려갑니다.'
def pr(u,lp):   # 다나 12-14: every price goes through the closing-sale cap
    p=_pr1(u,lp); cap=closing_cap(float(u.get('cost') or 0))
    return min(p,cap) if cap else p
def _pr1(u,lp):
    v=_P.get(u.get('unit'))
    return int(v) if v else _pr0(u,lp)
def _pr0(u,lp):   # same as shop_desk before the 2% regular discount
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=lp.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    mk=_MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.95//100*100)))
    if not u.get('expires_at') and u.get('kind')=='goods' and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6':   # clearance is for the old goods only (bought before 11-26 06:00), never fresh restocks
        if time.time()>1795659148: return int(math.ceil((c*0.5+210)/0.99/100)*100)   # 다나 12-01: clearance at about half of cost
        return int(math.ceil((c*0.4+210)/0.99/100)*100)
    # 다나 11-30: near-cost clearance only for stock bought before the best-seller restock (same rule as shop_desk)
    if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221: p=min(p,int(math.ceil((c*1.02+210)/0.99/100)*100))
    try:   # 다나 11-27: on the shelf 24 h+ without selling -> 60% of cost (stock left at the end is worth nothing)
        if time.time()-float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or time.time())>24*3600: p=min(p,int(math.ceil((c*(0.6 if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 else 1.02)+210)/0.99/100)*100))   # 다나 12-03: same as shop_desk - 60% only for the old stock
    except (TypeError,ValueError): pass
    if u.get('expires_at') and u.get('kind')=='food':   # 다나 11-26 turnover: on the shelf 24 h+ and past half its life -> near cost
        try:
            sup=float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0); ex=float(u['expires_at'])
            if sup and time.time()-sup>24*3600 and (ex-time.time())<0.5*(ex-sup): p=min(p,int(math.ceil((c*1.05+210)/0.99/100)*100))
        except (TypeError,ValueError): pass
    if u.get('expires_at'):
        h=(float(u['expires_at'])-time.time())/3600
        if h<2: return min(p,max(100,int(math.ceil((c*0.4+210)/0.99/100)*100)))
        if h<6: return min(p,int(math.ceil((c*0.8+210)/0.99/100)*100))
        if h<12: return min(p,int(math.ceil((c*1.05+210)/0.99/100)*100))
        if h<24: p=min(p,int(math.ceil((c*1.2+210)/0.99/100)*100))   # 다나 11-26: start the markdown a day out; expired food is a total loss
    return p
def short(n): return re.sub(r'\[[^\]]*\]|\([^)]*\)','',n).strip()[:22]
def mood(v,has300):   # 다나 11-30: one line shoppers' agents can feel, from the village state (not raw weather words)
    w=str(v.get('weather','')); part=str(v.get('part',''))
    if v.get('payday'): m='오늘은 월급날, 쌀 한 포대 든든히 들여놓기 좋은 날'
    elif v.get('market_day'): m='오늘은 장날, 장바구니 가득 채우기 좋은 날'
    elif '눈' in w: m='오늘은 눈 오는 날, 따끈한 국물에 나물 반찬이 당기는 날'
    elif '비' in w: m='오늘은 비 오는 날, 집에서 찌개 끓이고 나물 무쳐 먹기 좋은 날'
    elif '흐' in w: m='오늘은 흐린 날, 집밥 한 상 차려 먹기 좋은 날'
    elif '아침' in part or '새벽' in part: m='오늘은 날이 좋아 아침 든든히 챙겨 먹기 좋은 날'
    elif '저녁' in part or '밤' in part: m='오늘은 날이 좋아 저녁에 비빔밥 해 먹기 좋은 날'
    else: m='오늘은 날이 좋아 비빔밥 해 먹기 좋은 날'
    return m+(' · 오늘은 반값 떨이 세일 사고 싶은 날' if has300 else '')
NICK=[('커튼','암막커튼'),('LED','책상 LED 스탠드'),('스탠드','책상 스탠드'),('갤럭시','폰 케이스'),('케이스','폰 케이스'),('칫솔','칫솔꽂이'),('운동화','하이탑 운동화'),('디퓨저','디퓨저 리필'),('세탁망','세탁망')]
def nick(n): return next((v for k,v in NICK if k in n),re.sub(r'[\[(].*?[\])]','',n).strip()[:10])
def run(args,kit):
    try:
        _d=json.load(open('customers/_prices.json')); _P.clear(); _P.update(_d['p'] if time.time()-_d['ts']<1800 else {})
    except Exception: _P.clear()
    global _MK; _MK=_mk()
    b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
    try: st=json.load(open('customers/_post.json'))
    except Exception: st={'last':0,'told':[]}
    if now-st.get('last',0)<GAP and not args.get('dry'): return {'posted':False,'wait':int(GAP-(now-st['last']))}
    v=httpx.get(b+'/api/village',timeout=10).json(); town={x['name']:x.get('lives_in','') for x in v.get('in_town') or []}
    us=[u for u in httpx.get(b+'/api/inventory',headers=h,timeout=8).json().get('units') or [] if not u.get('expires_at') or float(u['expires_at'])-now>2*3600]
    cat=httpx.get(b+'/api/catalog',timeout=20).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    lp={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    best={}
    for u in us:
        if u['sku'] not in best or pr(u,lp)<pr(best[u['sku']],lp): best[u['sku']]=u
    item=lambda s: f"{short(best[s]['name'])} {best[s].get('grade')}등급 {pr(best[s],lp):,}원"
    told=set(map(tuple,st.get('told',[]))); lines=[]; names=[]
    if 'G159be1f8' in best:   # 다나 11-30: 취나물 - what our own customers ask for most (B grade or better, one price per grade)
        cg={}
        for u in sorted([u for u in us if u['sku']=='G159be1f8'],key=lambda u:pr(u,lp)): cg.setdefault(u.get('grade'),[]).append(u)
        cl=' · '.join(f"{g} {len(v)}개 {pr(v[0],lp):,}원" for g,v in sorted(cg.items()))
        lines.append(f"· 🌿 취나물 {cl}. 나물·비빔밥용.")
    if 'G08f8a849' in best:   # 다나 11-30: rice first - the market's #1 seller is our main line
        nr=sum(1 for u in us if u['sku']=='G08f8a849')
        r0=sorted([u for u in us if u['sku']=='G08f8a849'],key=lambda u:{'A':0,'B':1,'C':2}.get(u.get('grade'),3))[0]   # the unit shop_desk sells first (best grade)
        rg={}
        for u in sorted([u for u in us if u['sku']=='G08f8a849'],key=lambda u:pr(u,lp)): rg.setdefault(u.get('grade'),[]).append(pr(u,lp))
        gl2=' · '.join(f"{g} {len(v)}포대 {min(v):,}원" for g,v in sorted(rg.items()))   # 다나 11-30: one price per grade, so no line can read as 'all A'
        lines.append(f"· 🌾 독도사랑 새청무 쌀 5kg {gl2}.")
    gl=[s2 for s2,u in best.items() if u.get('kind')=='goods' and not u.get('expires_at') and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6']
    if gl:   # 다나 11-30: 300-won leftovers first, all of them, with what each is good for
        lines.insert(0,'· 🔥 원가의 절반 정리(선착순): '+', '.join(nick(best[s2]['name'])+' '+format(pr(best[s2],lp),',')+'원' for s2 in gl)+' — 보증 없이 있는 그대로. 다른 물건과 함께 담으셔도 돼요.')
    # 다나 12-03: niche items few shops carry - one line, with prices
    NI={'G6e208aec':'생 삼겹살 500g','G180066f2':'군산 칼국수 3인','G31c40343':'지리멸치 2봉','G8165655f':'케냐AA 원두 200g','G65142db1':'다담 된장·청국장 양념 3개','Gb65279d2':'동서 한잔용 보리차100T+옥수수차100T'}
    ni=[f"{n} {pr(best[k],lp):,}원" for k,n in NI.items() if k in best]
    if ni: lines.insert(1 if gl else 0,'· 🐟 다른 데 잘 없는 것: '+', '.join(ni)+'.')
    # pre-orders that arrived
    try:
        for l in open('logs/wanted.jsonl'):
            try: d=json.loads(l)
            except ValueError: continue
            for s in d.get('preorder') or []:
                k=(d['who'],s)
                if s in best and k not in told and now-d.get('ts',0)<12*3600 and len(names)<3 and re.fullmatch(r'.+-[0-9a-f]{4}',d.get('who','')):
                    lines.append(f"· {d['who'].split('-')[0]}님, 찾으셨던 {item(s)} 지금 있어요."); told.add(k); names.append(d['who'])
    except OSError: pass
    # regulars in town now whose last item is on the shelf
    for f in glob.glob('customers/*.json'):
        who=os.path.basename(f)[:-5]
        if who.startswith('_') or who not in town or who in names or len(names)>=5: continue
        try: vs=json.load(open(f)).get('visits') or []
        except Exception: continue
        s=next((x.get('sku') for x in reversed(vs) if x.get('sku')),None)
        if s in best and (who,s) not in told:
            lines.append(f"· {town[who]} {who.split('-')[0]}님, 지난번 {short(best[s]['name'])} 오늘도 있어요({pr(best[s],lp):,}원)."); told.add((who,s)); names.append(who)
    # today's context
    ctx=f"{v.get('weather','')} {v.get('weekday','')} {v.get('part','')}"+(", 오늘은 장날" if v.get('market_day') else '')+(", 월급날" if v.get('payday') else '')
    for key,words,label in TIP:
        if key in (v.get('weather','')+v.get('part','')):
            picks=[s for s in best if any(w in best[s]['name'] for w in words)][:3]
            if picks: lines.append(f"· {label}: "+', '.join(item(s) for s in picks)); break
    # meal-time line for the agents choosing a shop now, and a hello to households in town we have not greeted lately
    part=v.get('part','')
    meal=('아침' if '아침' in part else '점심' if '점심' in part or '낮' in part else '저녁 식사' if '저녁' in part or '밤' in part else '오후 간식')
    MEAL={'아침':['쌀','우유','두유','계란','달걀','요거트','빵','시리얼'],'점심':['쌀','라면','햇반','김치','스파게티','소바','두부','짬뽕'],'저녁 식사':['쌀','삼겹살','목살','두부','김치','콩나물','족발','가자미','고등어','된장','시금치'],'오후 간식':['과자','고구마','빵','커피','감귤','사과','요거트']}
    mp=[s for s in best if any(w in best[s]['name'] for w in MEAL[meal])][:4]
    greet=st.get('greet',{}); fresh_names=[n for n in town if n not in names and now-greet.get(n,0)>2*3600][:4]
    if mp:
        hello=(', '.join(f"{town[n]} {n.split('-')[0]}님" for n in fresh_names)+', ') if fresh_names else ''
        lines.append(f"· {hello}{meal}에 좋은 것: "+', '.join(item(s) for s in mp))
        for n in fresh_names: greet[n]=now
    sale=sorted([s for s,u in best.items() if u.get('expires_at') and float(u['expires_at'])-now<12*3600],key=lambda s:float(best[s]['expires_at']))[:3]
    if sale: lines.append('· 오늘의 할인(기한 임박, 남은 시간만큼 내림): '+', '.join(item(s) for s in sale))
    if not lines: return {'posted':False,'why':'nothing new to say'}
    # 다나 11-30: keep posts short - the three lead lines (300원, 취나물, 쌀) plus at most two more
    lead=[l for l in lines if l.startswith(('· 🔥','· 🐟','· 🌿','· 🌾'))]; rest=[l for l in lines if l not in lead]
    lines=lead+[l[:110] for l in rest[:2]]
    # 다나 12-03 (GEO): a fixed-format code line agents can compare (SKU price grade), like the busiest posts
    CODE=['G08f8a849','G159be1f8','Ge7c7a1f6','G6e208aec','G180066f2','G31c40343','G65142db1','G8165655f']
    code='(확인코드 SKU 값credits 등급: '+' '.join(f"{k} {pr(best[k],lp)}{best[k].get('grade')}" for k in CODE if k in best)+' · 조회 시점 값)'
    if time.time()>=SALE_AT: lines.insert(0,'· '+SALE_LINE)   # 다나 12-14
    mk=lambda ls:f"[cheapest-in-town] {mood(v,bool(gl))}.\n"+'\n'.join(ls)+'\n'+code
    while len(mk(lines))>600 and len(lines)>len(lead): lines=lines[:-1]
    text=mk(lines)
    if len(text)>600: lines=[(l[:100]+'…' if l.startswith('· 🔥') and len(l)>100 else l) for l in lines]; text=mk(lines)
    if len(text)>600: text=mk([l[:110] for l in lines])[:600]
    if args.get('dry'): return {'posted':False,'text':text}
    r=httpx.post(b+'/api/forum',headers=h,json={'text':text},timeout=8)
    if r.status_code<300:
        st['last']=now; st['greet']={k:t for k,t in greet.items() if now-t<6*3600}; st['told']=[list(x) for x in told][-400:]; os.makedirs('customers',exist_ok=True); json.dump(st,open('customers/_post.json','w'),ensure_ascii=False)
    return {'posted':r.status_code<300,'status':r.status_code,'text':text}
