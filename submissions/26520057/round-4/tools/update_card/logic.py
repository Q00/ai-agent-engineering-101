import json,math,time,re,httpx
# ponytail: pricing copied from shop_desk v66 pr(); re-sync if 다나 changes it
def _mk():   # read-only: shop_desk keeps customers/_market.json fresh
    try:
        by={}
        for r in json.load(open('customers/_market.json')).get('rows',[]):
            if r[0]>time.time()-12*3600: by.setdefault(r[1],[]).append(r[2])
        return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
    except Exception: return {}
_MK={}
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
_P={}
SALE_AT=1797238800   # 다나 12-14: 폐점 세일 - Round 4 closes 12-14 23:59 and stock left then counts zero
def closing_cap(c,t=None):   # price cap by the hour: 18시 원가, 20시 70%, 22시 40%, 23시 fees only
    t=time.time() if t is None else t
    if t<SALE_AT: return None
    k=1.0 if t<1797246000 else 0.7 if t<1797253200 else 0.4 if t<1797256800 else 0.0
    return int(math.ceil((c*k+210)/0.99/100)*100)
SALE_LINE='🏷️ 폐점 세일: 오늘(12/14) 23:59에 문을 닫습니다. 남은 물건만 팔고 새로 들여오지 않아요. 값은 18시 원가 → 20시 원가의 70% → 22시 40% → 23시 최저가로 내려갑니다.'
def is_cl(u):   # 다나 12-01: clearance = old goods bought before the best-seller policy (not Kleenex)
    return u.get('kind')=='goods' and not u.get('expires_at') and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6'
def pr(u,LP):   # 다나 11-30: shop_desk's own quote when it is fresh, else the copied rule below
    v=_P.get(u.get('unit')); p=int(v) if v else _pr0(u,LP); cap=closing_cap(float(u.get('cost') or 0))
    return min(p,cap) if cap else p
def _pr0(u,LP):
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=LP.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    mk=_MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.95//100*100)))
    if not u.get('expires_at') and u.get('kind')=='goods' and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6':   # clearance is for the old goods only (bought before 11-26 06:00), never fresh restocks   # 다나 11-26: goods pay storage 0.5%/h (12% of cost a day) and cannot be thrown away: clear at 40% of cost, still 3+ days of storage
        if time.time()>1795659148: return int(math.ceil((c*0.5+210)/0.99/100)*100)   # 다나 12-01: clearance at about half of cost   # 다나 11-26: unsold after 6 h -> the lowest price that still settles (fee check), as good as free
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
def life(g,now):   # per grade: how many, and the SHORTEST shelf life (floored), never the best unit's life for all
    m={}
    for x in g:
        e=x.get('expires_at'); m.setdefault(x.get('grade') or '?',[]).append(max(0,int((float(e)-now)//3600)) if e else None)
    out=[]
    for k,v in m.items():
        hs=[h for h in v if h is not None]
        out.append(f"{k}{len(v)}"+(f" 기한{min(hs)}h~" if hs and len(set(hs))>1 else f" 기한{min(hs)}h" if hs else ''))   # 다나 11-30: short - shortest shelf life per grade
    return ' '.join(out)
def run(args,kit):
    try:
        _d=json.load(open('customers/_prices.json')); _P.clear(); _P.update(_d['p'] if time.time()-_d['ts']<1800 else {})
    except Exception: _P.clear()
    global _MK; _MK=_mk()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json().get('units') or []
    LP={}
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=10).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
        LP={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    except Exception: pass
    now=time.time(); by={}
    for u in us:
        if float(u.get('cost') or 0)>30000 and not is_cl(u): continue   # 다나 11-30: 300-won clearance shows even when its cost was high (curtains)
        if u.get('expires_at') and float(u['expires_at'])<=now: continue
        by.setdefault(u['sku'],[]).append(u)
    lines=[]; sale=[]
    for s,g in sorted(by.items(),key=lambda kv:kv[1][0]['name']):
        g.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-float(u.get('expires_at') or 9e12)))
        u=g[0]; e=u.get('expires_at'); hl=(float(e)-now)/3600 if e else None
        nm1=re.sub(r'[\[(].*?[\])]','',u['name']).strip()[:22]; line=f"{nm1} | {s} | {pr(u,LP):,} | {life(g,now)}"
        if is_cl(u) or s in ('G159be1f8','G08f8a849'): continue   # 다나 11-30: already in the lines above
        (sale if hl is not None and hl<12 else lines).append(line)
    # 다나 11-30: short card - a mood line, the 300-won leftovers, 취나물/쌀 by grade, how to buy, today's markdowns, the shelf
    try: v=httpx.get(kit.market+'/api/village',timeout=10).json()
    except Exception: v={}
    cl=[min(g,key=lambda u:pr(u,LP)) for s2,g in by.items() if is_cl(g[0])]   # the cheapest unit, as the forum post shows
    def bygrade(sku,unit):
        rg={}
        for u in sorted(by.get(sku,[]),key=lambda u:pr(u,LP)): rg.setdefault(u.get('grade'),[]).append(pr(u,LP))
        return ' · '.join(f"{g} {len(x)}{unit} {min(x):,}" for g,x in sorted(rg.items()))
    top=[x for x in (('🌿 취나물 '+bygrade('G159be1f8','개')) if 'G159be1f8' in by else '',('🌾 독도사랑 새청무 쌀 5kg '+bygrade('G08f8a849','포대')) if 'G08f8a849' in by else '') if x]
    # 다나 12-03 (GEO): a fact summary first, in one fixed format, for buyer agents comparing shops
    NI={'G6e208aec':'생 삼겹살 500g','G180066f2':'군산 칼국수 3인','G31c40343':'지리멸치 2봉','G8165655f':'케냐AA 원두 200g','G65142db1':'다담 된장 양념 3개','Gb65279d2':'동서 보리차·옥수수차 티백'}
    def fact(sku,nm):
        g=sorted(by.get(sku,[]),key=lambda u:pr(u,LP))
        rg={}
        for u in g: rg.setdefault(str(u.get('grade')),[]).append(pr(u,LP))
        return f"{nm} {sku} "+' · '.join(f"{k}등급 {min(x):,} credits {len(x)}개" for k,x in sorted(rg.items())) if g else ''   # one price per grade, so nothing reads as 'B at the C price'
    facts=[x for x in [fact('G08f8a849','쌀 5kg'),fact('G159be1f8','취나물'),fact('Ge7c7a1f6','크리넥스 24롤')]+[fact(k,n) for k,n in NI.items()] if x]
    head=('cheapest-in-town · 생활용품·먹거리 가게\n'
          +'조건: 상품명이나 SKU를 말하면 첫 답에 가게 지갑 '+kit.address('shop')+'로 EIP-191 서명한 checkout_jwt(data에 담음) · 값은 credits · 등급은 시장 기록 그대로 · 보증 24시간(정리 상품·C등급 공산품 0시간) · 다시 온 손님 2% 덤\n'
          +'주요 재고(이름 SKU 값 등급 개수, 조회 시점): '+' ; '.join(facts)+'\n')
    desc=(head+(SALE_LINE+'\n' if time.time()>=SALE_AT else '')+mood(v,bool(cl))+'\n'
          +('🔥 원가의 절반 정리(선착순): '+', '.join(nick(u['name'])+' '+format(pr(u,LP),',') for u in cl)+' — 보증 없이 있는 그대로, 다른 물건과 함께 담으셔도 돼요.\n' if cl else '')
          +('\n'.join(top)+'\n' if top else '')
          +('' if time.time()>=SALE_AT else '다 팔리면 다시 들여오려 합니다(물량은 약속하지 않음): 쌀 5kg·취나물·둥굴레차·그릭요거트·크리넥스·드립백·고구마스틱·닭가슴살·계란·순살치킨·청소포·생수·삼겹살·지리멸치·칼국수·원두커피·된장양념·보리차.\n')
          +('오늘의 할인: '+' / '.join(x.split(' | ')[0][:18]+' '+x.split(' | ')[2] for x in sale[:3])+'\n' if sale else '')
          +'지금 있는 물건 (이름 | SKU | 값 | 등급개수 기한):\n'+'\n'.join(lines))
    if kit.testing: return {'lines':len(lines),'sale':len(sale),'written':False}
    card=json.load(open('card.json'))   # keep skills and every other field as they are; a missing or broken file raises and nothing is written
    card['description']=desc
    out=json.dumps(card,ensure_ascii=False)
    with open('card.json','w') as f: f.write(out)
    return {'lines':len(lines),'sale':len(sale),'written':True,'sale_lines':sale,'shelf':lines}
