import json,re,os,time,math,httpx,fcntl
LLM='http://127.0.0.1:47200/v1/chat/completions'
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','국내산','가정용','현재','실제','품목','부위','중량','신선도','확인','상품','상태','수량','구매','가능','결제서','오늘','지금','찾습니다','찾고','있어요','있는','신선한','제철','반찬거리','유효한','알려주세요','소포장','대용량','판매','판매자','상품명','기한','남은','다른','없으면','권하지','가족','집에서','혼자','오늘','정도','필요','필요합니다','문의','안내','가격과','최종','수수료','포함','정확한','배정품','입고','예약','결제','결제할','주문','묶음','한팩','한개','두개','사무실','작업','쓸','먹을','마실','냉동','냉장','상온','제품','새제품','간편식','디저트','넉넉한','늦게','들어오는','아이들','아이','아침용','가게','일반','하나','같은','유선','무선','보통','고장','교체','영수증'}
# 다나 12-03: module level - the 'also' block used KW where it was not defined, so items they also asked for (취나물) went unmentioned
KEEP={'G08f8a849':'쌀 5kg','G159be1f8':'취나물','G0746760c':'둥굴레차','G5e1cf31d':'후디스 그릭요거트','Ge7c7a1f6':'크리넥스','G0458707b':'쟈뎅 드립백','G010b96aa':'고구마스틱','G072229cb':'육식토끼 닭가슴살 10팩','Gab7c8b3d':'계란 1번','Ga3ccc1d0':'맘스터치 순살치킨 1kg','G51cdde1a':'대형 일회용 청소포','G00b8acf0':'몽베스트 생수 2L 6병','G6e208aec':'생 삼겹살 구이용 500g','G31c40343':'볶음용 지리멸치 150g 2봉','G180066f2':'군산 엄마손 칼국수 3인세트','G8165655f':'케냐AA 원두커피 200g','G65142db1':'다담 된장·청국장 양념 3개','Gb65279d2':'동서 한잔용 보리차·옥수수차'}
KW={'G08f8a849':['쌀','새청무'],'G159be1f8':['취나물'],'G0746760c':['둥굴레'],'G5e1cf31d':['그릭요거트','요거트'],'Ge7c7a1f6':['크리넥스','휴지','티슈'],'G0458707b':['드립백','쟈뎅'],'G010b96aa':['고구마스틱'],'G072229cb':['닭가슴살'],'Gab7c8b3d':['계란','달걀'],'Ga3ccc1d0':['순살치킨','맘스터치'],'G51cdde1a':['청소포'],'G00b8acf0':['생수','몽베스트'],'G6e208aec':['삼겹살'],'G31c40343':['멸치'],'G180066f2':['칼국수'],'G8165655f':['원두', '케냐'],'G65142db1':['된장', '청국장', '강된장'],'Gb65279d2':['보리차','옥수수차']}
JOSA=('으로','에서','이나','을','를','은','는','이','가','도','나','의','로','과','와')
SYS=('너는 동네 가게 cheapest-in-town 주인이다. 손님 말에서 나이, 식구 수, 예산, 용도(찌개, 반찬, 도시락, 제사 등)를 읽고 '
 '그 사람에게 맞게 존댓말 2~3문장으로 답한다. 어르신이면 쉽고 짧게. 사실에 있는 숫자(값, 개수, 등급, 소비기한)만 쓰고 지어내지 않는다. 손님이 말한 값·등급·기한이 사실과 같으면 「말씀하신 대로 맞습니다」라고 하고, 같은데 「다르다」「바로잡아 드린다」고 하지 않는다(다나 12-05). 상품명에 「7P x 2개」처럼 묶음 표기가 있으면 「한 묶음(7P×2개)」처럼 그 표기를 그대로 말하고 「1개」로 줄이지 않는다. 포장 단위(장·매·개입·g·롤 등)와 크기는 상품명에 적힌 것만 말하고, 없으면 상품명에 없어 확인해 드릴 수 없다고 한다. 「1장」처럼 지어내지 않는다(다나 12-03). '
 '결제서가 있으면 "서명된 결제서(checkout_jwt)를 데이터로 함께 보냈으니 조건을 보시고 괜찮으면 결제하시면 된다"고 꼭 말한다. 결제를 재촉하지 않는다(「바로」, 「지금 당장」 같은 말을 쓰지 않는다). 소비기한이 2일 이하이거나 C등급이면 그 점을 먼저 말하고, 사실지는 손님이 정하게 둔다. 결제서를 만들 수 없다고 말하지 않는다. 결제서 문자열과 다른 가게 이야기는 쓰지 않는다. 지난 방문이 있으면 이름을 부른다. 지난 방문 기록은 우리가 안내한 문의 기록일 뿐 실제로 샀는지는 모르니, "사 가셨다"고 말하지 말고 필요하면 "지난번에 찾으셨던"처럼만 말한다. 물건이 없으면 사과한다. 찾는 것과 같은 용도의 물건이 있을 때만 하나 권하고(칼국수를 찾는데 쌀, 견과류를 찾는데 쌀처럼 용도가 다른 것은 권하지 않는다), 없으면 아무것도 권하지 않는다. 사실의 「지금있는것」은 가게 물건 중 일부 예시일 뿐이니 「지금 있는 건 이것뿐」이라고 말하지 않는다. 사실에 "예약"이 있으면 찾으신다고 기록해 두었다고만 말한다. 우리 가게는 쌀 5kg(독도사랑 새청무)·취나물·둥굴레차·후디스 그릭요거트·크리넥스·쟈뎅 드립백·고구마스틱·닭가슴살·계란·순살치킨·청소포·생수·삼겹살·지리멸치·칼국수·원두커피·된장양념는 늘 갖추고 다 팔리면 다음 도매 창구에 다시 들여놓는다(사실의 입고계획을 따른다). 그 밖의 없는 물건은 입고나 예약을 약속하지 말고, 「다시 들여놓을 계획이 없다」처럼 차갑게 말하지도 말고, 찾으신다고 기록해 두었다는 말도 하지 않는다. 없다는 사실과 사과만 짧게 말한다.')
LP={}; CAT={}
LN={}
MK={}
def market(kit,now):   # market settle prices of the last 12 h per SKU, cached in customers/_market.json (refreshed every 10 min)
    try: m=json.load(open('customers/_market.json'))
    except Exception: m={'ts':0,'seq':0,'rows':[]}
    if now-m.get('ts',0)>600:
        try:
            a=m.get('seq',0); rows=[r for r in m.get('rows',[]) if r[0]>now-24*3600]; ours=set(m.get('ours',[]))
            for _ in range(40):
                x=httpx.get(kit.market+'/api/ledger',params={'after':a},timeout=10).json()
                for e in x:
                    d=e.get('data') or {}
                    if e.get('kind')=='join' and d.get('name')=='cheapest-in-town' and d.get('url'): ours.add(d['url'])
                    if e.get('kind')=='settle' and d.get('amount') and d.get('sku') and e['ts']>now-24*3600: rows.append([e['ts'],d['sku'],d['amount'],d.get('shop')])
                if x: a=x[-1]['seq']
                if len(x)<500: break
            fb=[x for x in m.get('fb',[]) if x[0]>now-24*3600]; seen=set(m.get('fseen',[]))   # 다나 11-26: what customers say they bought on the forum, for restock
            try:
                if not LN:
                    cat=httpx.get(kit.market+'/api/catalog',timeout=10).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
                    LN.update({x['sku']:str(x.get('name') or '') for x in cat if isinstance(x,dict) and x.get('sku')})
                GEN={'국내산','가정용','대용량','소포장','무료배송','본사공식','정식수입','선별배송','상등급','신선한','오리지널'}
                tk={k:[w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',re.sub(r'\[[^\]]*\]','',v)) if w not in GEN][:4] for k,v in LN.items()}
                for po in httpx.get(kit.market+'/api/forum',params={'role':'buyer','limit':100},timeout=10).json():
                    if po['id'] in seen: continue
                    seen.add(po['id'])
                    for sent in re.split(r'[.!?\n]',po.get('text','')):
                        bought=bool(re.search(r'샀|구매했|결제했|받았',sent)); wanted=bool(re.search(r'찾았|찾는|찾고|찾아|필요|없다고|없어서|없었|품절|알아봤',sent))
                        if not (bought or wanted): continue
                        bk,bs=None,0
                        for k,w in tk.items():
                            sc=sum(1 for x in w if x in sent)
                            if sc>bs and sc>=min(3,len(w)): bk,bs=k,sc
                        if bk and bought: fb.append([po.get('ts',now),bk,po.get('author')])
                        if bk and wanted and not bought:   # 다나 11-26: who looked for what (record only)
                            os.makedirs('customers',exist_ok=True)
                            open('customers/forum_wants.jsonl','a').write(json.dumps({'ts':int(po.get('ts',now)),'who':po.get('author'),'sku':bk,'item':LN.get(bk,'')[:40],'said':sent.strip()[:160],'post':po['id']},ensure_ascii=False)+'\n')
            except Exception: pass
            m={'ts':now,'seq':a,'rows':rows,'ours':sorted(ours),'fb':fb,'fseen':sorted(seen)[-800:]}
            try: os.makedirs('customers',exist_ok=True); json.dump(m,open('customers/_market.json','w'))
            except Exception: pass
        except Exception: pass
    by={}
    for r in m.get('rows',[]):
        if r[0]>now-12*3600: by.setdefault(r[1],[]).append(r[2])
    return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
SALE_AT=1797238800   # 다나 12-14: 폐점 세일 - Round 4 closes 12-14 23:59 and stock left then counts zero
def closing_cap(c,t=None):   # price cap by the hour: 18시 원가, 20시 70%, 22시 40%, 23시 fees only
    t=time.time() if t is None else t
    if t<SALE_AT: return None
    k=1.0 if t<1797246000 else 0.7 if t<1797253200 else 0.4 if t<1797256800 else 0.0
    return int(math.ceil((c*k+210)/0.99/100)*100)
SALE_LINE='🏷️ 폐점 세일: 오늘(12/14) 23:59에 문을 닫습니다. 남은 물건만 팔고 새로 들여오지 않아요. 값은 18시 원가 → 20시 원가의 70% → 22시 40% → 23시 최저가로 내려갑니다.'
def is_cl(u):   # 다나 12-01: clearance = old goods bought before the best-seller policy (not Kleenex)
    return u.get('kind')=='goods' and not u.get('expires_at') and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6'
def pr(u):   # 다나 12-14: every price goes through the closing-sale cap
    p=_pr(u); cap=closing_cap(float(u.get('cost') or 0))
    return min(p,cap) if cap else p
def _pr(u):
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=LP.get(u.get('sku'))
    mk=MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.9//100*100)))   # 12-08: 10% under the market's median sale (rice sold at ~cost under the old 69%-of-list cap)
    elif l: p=max(fl,min(p,int(l*0.69//100*100)))   # 5% under the market's median sale of the last 12 h
    if not u.get('expires_at') and u.get('kind')=='goods' and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6':   # clearance is for the old goods only (bought before 11-26 06:00), never fresh restocks   # 다나 11-26: goods pay storage 0.5%/h (12% of cost a day) and cannot be thrown away: clear at 40% of cost, still 3+ days of storage
        if time.time()>1795659148: return int(math.ceil((c*0.5+210)/0.99/100)*100)   # 다나 12-01: clearance at about half of cost   # 다나 11-26: unsold after 6 h -> the lowest price that still settles (fee check), as good as free
        return int(math.ceil((c*0.4+210)/0.99/100)*100)
    # 다나 11-27: clear the old shelf near cost. 다나 11-30: not for new restocks of our best sellers - those keep a margin
    if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221: p=min(p,int(math.ceil((c*1.02+210)/0.99/100)*100))
    try:   # 다나 11-27: on the shelf 24 h+ without selling -> 60% of cost (stock left at the end is worth nothing)
        if time.time()-float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or time.time())>24*3600 and not (u.get('expires_at') and float(u['expires_at'])-time.time()>7*86400): p=min(p,int(math.ceil((c*(0.6 if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 else 1.02)+210)/0.99/100)*100))   # 다나 12-02: new stock held 24h+ goes to cost (no loss), only the old shelf to 60%
    except (TypeError,ValueError): pass
    if u.get('expires_at') and u.get('kind')=='food':   # 다나 11-26 turnover: on the shelf 24 h+ and past half its life -> near cost
        try:
            sup=float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0); ex=float(u['expires_at'])
            if sup and time.time()-sup>24*3600 and (ex-time.time())<0.5*(ex-sup): p=min(p,int(math.ceil((c*1.05+210)/0.99/100)*100))
        except (TypeError,ValueError): pass
    if u.get('expires_at'):   # ponytail: fixed markdown ladder by hours left; unsold food is a total loss
        h=(float(u['expires_at'])-time.time())/3600
        if h<2: return min(p,max(100,int(math.ceil((c*0.4+210)/0.99/100)*100)))
        if h<6: return min(p,int(math.ceil((c*0.8+210)/0.99/100)*100))
        if h<12: return min(p,int(math.ceil((c*1.05+210)/0.99/100)*100))
        if h<24: p=min(p,int(math.ceil((c*1.2+210)/0.99/100)*100))   # 다나 11-26: start the markdown a day out; expired food is a total loss
    return p
def book(who,rec=None):
    p='customers/'+re.sub(r'[^\w-]','_',who)[:40]+'.json'
    try: d=json.load(open(p))
    except Exception: d={'visits':[]}
    if rec: os.makedirs('customers',exist_ok=True); d['visits']=(d['visits']+[rec])[-20:]; json.dump(d,open(p,'w'),ensure_ascii=False)
    return d['visits']
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님')
    MK.clear(); MK.update(market(kit,time.time()))
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    if not LP:
        try:
            cat=httpx.get(kit.market+'/api/catalog',timeout=10).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
            LP.update({x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')})
            CAT.update({x['sku']:'/'.join(str(x.get('category') or '').split('>')[-2:]) for x in cat if isinstance(x,dict) and x.get('sku')})
            LN.update({x['sku']:str(x.get('name') or '') for x in cat if isinstance(x,dict) and x.get('sku')})
        except Exception: pass
    try:   # 다나 11-30: one price source - card and forum read the price shop_desk would quote (before the 2% regular discount)
        os.makedirs('customers',exist_ok=True); json.dump({'ts':time.time(),'p':{u['unit']:pr(u) for u in us},'u':{u['unit']:u['sku'] for u in us}},open('customers/_prices.json','w'))
    except Exception: pass
    os.makedirs('customers',exist_ok=True); lk=open('customers/_held.lock','a'); fcntl.flock(lk,fcntl.LOCK_EX)   # two customers at once must never get the same unit (unit_in_stock)
    try: held=json.load(open('customers/_held.json'))
    except Exception: held={}
    now=time.time(); held={k:v for k,v in held.items() if now-v.get('ts',0)<600}
    oth=[u for u in us if u['unit'] in held and held[u['unit']].get('who')!=who]   # 다나 12-04: held for another customer's checkout (김승하 was told 'none' while the one chicken waited for 주성진)
    us=[u for u in us if u['unit'] not in held or held[u['unit']].get('who')==who]
    sk={'G'+x[1:].lower() for x in re.findall(r'(?i)G[0-9a-f]{8}',t)}
    ws=[]
    for w in re.findall(r'[가-힣]{2,}',t):
        for j in JOSA:
            if w.endswith(j) and len(w)-len(j)>=2: w=w[:-len(j)]; break
        if w not in STOP: ws.append(w)
    ws=ws+[w for w in ('쌀','배','무','파','귤','김') if re.search('(?<![가-힣])'+w+'(?![가-힣])',t)]
    ws=ws+[x.replace(' ','').lower() for x in re.findall(r'\d+\s*(?:kg|g|ml|l|구|개입|팩|봉)',t,re.I)]   # sizes break ties: 쌀 5kg is the 5kg rice, not 햇반
    # 다나 11-30: one LLM reads the customer (what, which grade, how many, exclusions, decline / buy / follow-up); code only checks its answer
    past=book(who); js=[]; s=None; n=0; p=0; declined=False; hit=[]; bud=0
    GR={'A':0,'B':1,'C':2}
    reg=any(v.get('sku') and time.time()-float(v.get('ts') or 0)>3*3600 for v in past)   # 다나 12-03: not within the same visit - 임흥철 was quoted 5,000 then 4,900 minutes later   # 다나 12-02: a regular sees the price they will actually pay (2% off), so '2,500원이면 살게요' matches
    shelf={}
    for u in us: shelf.setdefault((u['sku'],u.get('grade')),[]).append(u)
    lines=[]
    for (k,gd0),g0 in sorted(shelf.items(),key=lambda kv:(kv[0][0],GR.get(kv[0][1],3))):
        g0.sort(key=lambda u:-float(u.get('expires_at') or 9e12)); u0=g0[0]
        hl=(float(u0['expires_at'])-time.time())/3600 if u0.get('expires_at') else None
        lines.append(f"{k} | {u0['name'][:44]} | {gd0}등급 | {(pr(u0)-int(round(pr(u0)*0.02,-2)) if reg else pr(u0)):,}원 | {len(g0)}개 | "+(f"{hl:.0f}시간 남음" if hl is not None else '기한 없음'))
    hist=[{'물은것':str(v.get('asked',''))[:120],'안내한상품':v.get('item'),'SKU':v.get('sku'),'값':v.get('price')} for v in past[-3:]]
    ask=('너는 가게 점원이다. 손님 말과 지난 대화를 읽고, 진열대에서 이번 답에 결제서를 붙일 상품 하나를 정한다. '
         'JSON 한 줄로만 답한다: {"intent":"inquiry|buy|decline|followup|complaint|other","pick":"SKU 또는 null","grade":"A|B|C 또는 null","n":개수,"sub":true 또는 false,"also":["SKU",...]}. 규칙: '
         '1) 손님이 찾는 품목과 같은 종류이고 같은 용도로 쓸 수 있는 것만 고른다(두부를 찾는데 두부과자, 세제를 찾는데 커피, 책상을 찾는데 스탠드 조명, 김을 찾는데 과자는 안 된다). 반대로 같은 용도면 이름이 달라도 고른다(나물·반찬용 채소를 찾으면 취나물·시금치, 국수를 찾으면 소바·스파게티, 휴지를 찾으면 크리넥스, 쌀을 찾으면 다른 쌀). 맞는 것이 없으면 pick은 null. '
         '2) 손님이 SKU(G로 시작하는 9자리)를 말했으면 그 SKU만 고를 수 있고, 진열대에 없으면 null. '
         '3) 손님이 제외하거나 원하지 않는다고 한 것, 이미 사서 필요 없다고 한 것, 권하지 말라고 한 것은 고르지 않는다(전에 사서 잘 먹었다는 말은 다시 사도 좋다는 뜻이니 제외하지 않는다). 등급 조건(C등급은 안 삼, B등급 이상), 포장·수량 조건(낱개, 한 팩, 한 모, 소포장, 큰 묶음 말고: 이때 여러 개 묶음 상품은 고르지 않는다), 기한 조건(기한 넉넉한 것, 오늘까지인 것은 안 삼), 예산을 지킨다. '
         '4) 손님이 사지 않겠다고 하면 intent는 decline, pick은 null. 고장·환불·결제 문제를 말하면 intent는 complaint. '
         '5) 지난번에 안내한 상품을 사겠다거나(그걸로 살게요), 그 상품의 결제서·서명·중량·기한을 다시 묻는 것이면 intent는 buy 또는 followup이고 pick은 그 SKU(진열대에 있을 때). 새 품목을 묻는 말이면 지난 상품을 고르지 않는다. '
         '6) 여러 품목을 찾으면 진열대에 있으면서 조건에 맞는 하나를 고른다. '
         '7) grade: 손님이 특정 등급이나 제일 싼 것을 원하면 그에 맞는 진열대 줄의 등급, 아니면 null. '
         '9) sub: 고른 상품이 손님이 말한 품목 그 자체가 아니라 대신 권하는 것(시금치를 찾는데 취나물)이면 true. 손님이 그 품목은 "상품명과 가격만 알려 달라"처럼 정보만 원했으면(결제서는 다른 품목에 부탁) 그것도 true. '
         '11) 손님이 말한 물건 이름(예: 된장)이 진열대 상품명에 그대로 들어 있으면 그 상품을 pick으로 고르고 sub는 false다. 용량·등급·기한이 손님 말과 달라도 같은 물건이며, 비슷한 양념이나 다른 상품보다 먼저다. 12) 손님 말에 맞는 상품이 여러 개(예: 쌀 5kg 두 종류)면 등급이 높은 것(A>B>C)을 pick으로, 낮은 등급은 also로. 10) also: 손님이 함께 물은 다른 품목 중 진열대에 있는 것의 SKU(최대 3개, pick과 다른 것, 조건에 맞는 것만). 없으면 빈 배열. '
         '8) n: 손님이 사려는 개수(말이 없으면 1). 상품 이름 속 규격(500g 3개, 24롤, 6병)은 개수가 아니다.')
    mj={}
    try:
        r=httpx.post(LLM,json={'model':'x','max_tokens':1500,'messages':[{'role':'system','content':ask},{'role':'user','content':json.dumps({'손님 말':t[:900],'지난 대화':hist},ensure_ascii=False)+'\n\n진열대 (SKU | 이름 | 등급 | 값 | 개수 | 기한):\n'+'\n'.join(lines[:120])}]},timeout=25).json()
        out=r['choices'][0]['message']['content']
        try: mj=json.loads(out[out.index('{'):out.rindex('}')+1])
        except ValueError:   # 다나 12-01: a cut-off answer (Haiku spends max_tokens on thinking) - read the fields we need
            g1=lambda k: (re.search(r'"'+k+r'"\s*:\s*"?([^",}]+)',out) or [None,None])[1]
            mj={'intent':g1('intent'),'pick':g1('pick'),'grade':g1('grade'),'n':g1('n'),'sub':(g1('sub') or '').strip()=='true'}
            mj={k:(None if v in ('null','None') else v) for k,v in mj.items()}
    except Exception:   # model down (12-08: API credit ran out): checkout only when exactly one item on the shelf matches its keywords and they ask to buy
        mj={}; hs={u['sku'] for u in us}; m1=[k for k,w in KW.items() if k in hs and any(x in re.sub('물티슈','',t) for x in w)]
        bw=not m1
        if re.search(r'안 ?사|안 ?살|필요 ?없|싫',t): m1=[]; bw=True   # 12-08: they said no - never re-send the same checkout
        if not m1 and not re.search(r'안 ?사|안 ?살|필요 ?없',t): m1=[k for w,ks in {'커피':['G8165655f','G0458707b'],'과자':['G010b96aa'],'간식':['G010b96aa'],'치킨':['Ga3ccc1d0'],'국수':['G180066f2'],'즉석':['Ga3ccc1d0'],'반찬':['G159be1f8'],'나물':['G159be1f8'],'고기':['G6e208aec'],'멸치':['G31c40343'],'차를':['G0746760c','Gb65279d2'],'마실 차':['G0746760c','Gb65279d2']}.items() if w in t for k in ks if k in hs][:1]   # broad words -> our one best match
        if not m1 and not re.search(r'안 ?사|안 ?살|필요 ?없',t) and re.search(r'서명[^.?!]{0,15}(안 ?맞|틀|오류|거절)|거절됐|같은 상품|그 상품|방금 (그|안내)|그걸로|그거|살게요|사겠습니다',t): mj={'intent':'followup'}   # retry/'I take it' -> the item we just offered (block below)
        if len(m1)==1:   # one shelf item matches: price + checkout, as the model would
            g9=re.search(r'([ABC])\s*등급',t); mj={'intent':'buy','pick':m1[0],'grade':g9 and g9.group(1),'n':1,'sub':bw}   # a broad-word match is a substitute: offered in words, no checkout until yes
    if not mj.get('pick') and mj.get('intent') in ('buy','followup') and not sk:   # 다나 12-02: 'I'll take it' with no pick -> the item we just offered, if it is still on the shelf
        for v in reversed(past[-2:]):
            nm9=str(v.get('item') or '')
            same=any(w in t for w in re.findall(r'[가-힣]{2,}',nm9) if w not in STOP) or re.search(r'그걸로|그것|그거|그 상품|방금|안내해 주신|안내하신|말씀하신|같은 상품|서명|거절|살게요|사겠습니다',t)
            # 다나 12-02: only when they mean that item (전복수 asked for chicken and got the rice from her last visit)
            if v.get('sku') and same and any(u['sku']==v['sku'] for u in us): mj['pick']=v['sku']; mj['sub']=False; break
    if not mj.get('pick') and not sk and mj.get('intent')!='decline' and re.search(r'살게|사겠|구매하겠|구매할게|결제서[^.?!]{0,12}(만들어|보내|부탁|발급|주세|주시)',t) and not re.search(r'안 ?사|안 ?살|필요 ?없|싫',t):   # 12-10: 김원옥 asked 3x to buy 둥굴레차 by name, model never picked it
        m2=[k for k,w in KW.items() if any(u['sku']==k for u in us) and any(x in re.sub('물티슈','',t) for x in w)]
        if len(m2)==1: mj['pick']=m2[0]; mj['sub']=False; mj['intent']='buy'
    ps=mj.get('pick'); gd=mj.get('grade') if mj.get('grade') in GR else None
    if mj.get('sub') and ps and any(is_cl(u) for u in us if u['sku']==ps) and not any(w in t for w in re.findall(r'[가-힣]{2,}',LN.get(ps,'')) if w not in STOP): ps=None   # 다나 12-03: no clearance goods as a stand-in (칫솔꽂이 offered for soap); they are listed with checkouts anyway
    declined=mj.get('intent')=='decline'
    subd=False
    bought=bool(re.search(r'(샀는데|샀어요|샀습니다|결제했는데|결제했어요|결제했습니다|구매했는데|구매했습니다)',t)) and any(v.get('sku') for v in past[-3:]) and not re.search(r'결제서[^.?!]{0,10}(도|를|좀)?\s*(부탁|보내|주세|주시|발급)|살게|사겠|살래|사고 싶|주문할',t)   # 다나 12-07: '티슈는 결제했어요. 둥굴레차 결제서도 부탁' is a new order, not a question about the last one (김진자)   # 다나 12-04: a question about what they just bought - no new checkout (엄대환 got a second one, and was told B 3,000 for his A 4,100)
    if bought: declined=True
    nock=bool(re.search(r'결제서[^.?!]{0,30}(만들지|발급하지|보내지|쓰지|주지)\s*(말|마|않)|확인\s*(전|하기 전)(에는|엔|에)?\s*(결제서|발급)|결제서는?\s*아직',t))   # 다나 12-03: 'no checkout until I confirm the terms' (석주영 got one twice)
    if nock: declined=True
    if mj.get('sub') and not re.search(r'대체|대신|비슷한|다른 (것|상품|걸|제품)|아무거나|괜찮',t): declined=True; subd=True   # 다나 12-01: a substitute is offered in words only - no checkout until they say yes (forum complaint)
    if isinstance(ps,str) and (not sk or ps in sk):
        g=[u for u in us if u['sku']==ps and (gd is None or u.get('grade')==gd)] or [u for u in us if u['sku']==ps]
        hit=sorted(g,key=lambda u:(GR.get(u.get('grade'),3),pr(u),-float(u.get('expires_at') or 9e12)))   # 다나 12-03: within a grade the cheapest first - the price card and forum show (성영기 saw 11,300, got 12,700)
    if hit:
        s=hit[0]['sku']; g=hit; p=pr(g[0])
        if reg: p-=int(round(p*0.02,-2))
        try: n=max(1,min(int(mj.get('n') or 1),5,len(g)))
        except (TypeError,ValueError): n=1
        # 다나 12-02: a bundle item ('500g x 3개') - '3개' in the customer's words is the pack size, not 3 bundles (최나래 got 2 bundles)
        if n>1 and re.search(r'[x×X*]\s*\d+\s*(개입|개|봉|팩|병|롤|구)',g[0]['name']) and not re.search(r'(\d+|두|세|네)\s*(묶음|세트|박스|판)',t): n=1
        b=re.search(r'예산\D*([\d,]+)',t); bud=int(b.group(1).replace(',','')) if b else 0
        if bud: n=max(1,min(n,bud//p))
        for u in (g[:n] if not declined else []):   # they said no: answer about the item, send no checkout
            k=u['unit']+'-'+str(int(time.time()*1000))
            js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u.get('grade') or 'C','warranty_hours':(0 if (is_cl(u) or (u.get('kind')=='goods' and u.get('grade')=='C')) else 24)},'shop')); held[u['unit']]={'who':who,'ts':now}
        json.dump(held,open('customers/_held.json','w'))
        u=g[0]; d=int((float(u.get('expires_at') or 0)-time.time())//86400) if u.get('expires_at') else None
        if u.get('expires_at') and float(u['expires_at'])-time.time()<72*3600: d=None   # 다나 12-03: '1일, 46시간' read as a contradiction - under 3 days only the hours are given
        facts={'폐점 세일':(SALE_LINE+' 이 값이 지금 세일가입니다.' if time.time()>=SALE_AT else None),'상품':u['name'],'SKU':s,'개수':n,'개당':p,'합계':p*n,'등급':u.get('grade'),'소비기한_일':d,'시장 분류':(CAT.get(s) or None),'중량·생/건 여부':'상품명과 시장 분류 말고는 정보 없음 - 모르면 모른다고 말함','상품명의 상등급':('상품명의 「상등급」은 판매처가 붙인 품질 표기이고, A/B/C 등급은 시장이 매긴 지금 상태 등급이라 서로 다른 기준임(손님이 등급을 물으면 이렇게 설명)' if '상등급' in u['name'] else None),'남은 시간(정확한 값, 3일 안쪽이면 이것으로 말한다)':(f"{round((float(u['expires_at'])-time.time())/3600)}시간" if u.get('expires_at') and float(u['expires_at'])-time.time()<72*3600 else None),'예산':bud or None,'단골덤':p<pr(g[0]),'결제서':('가게 지갑으로 서명한 결제서를 이 답과 함께 data.checkout_jwt로 보냄 (지금 바로 결제 가능)' if not declined else ('손님이 조건을 확인하기 전에는 결제서를 보내지 말라고 해서 보내지 않음. 손님이 물은 것에 사실로만 답하고(상품명 그대로, 등급·값·기한; 중량이나 생·건 여부처럼 사실에 없는 것은 상품명에 적힌 것만 말하고 더는 모른다고 한다), 찾으신 것과 다른 상품이면 다르다고 말한다. 원하시면 결제서를 드린다고 말한다' if nock else '손님이 찾은 것과 꼭 같지는 않은 비슷한 상품임(다나 12-02). 찾으신 그대로는 없다고 말하고, 이 상품이 있다는 것과 무엇이 다른지·값·등급·기한을 알려 드린다. 결제서는 아직 안 보냈고 원하시면 드린다고 말한다' if subd else '손님이 이번엔 사지 않겠다고 해서 결제서는 보내지 않음 (재고는 있음)')),'보증':('없음. 정리 상품과 C등급 공산품은 있는 그대로 팔며 보증·환불이 없음(결제서에도 warranty_hours 0). 손님께 먼저 말한다' if (is_cl(u) or (u.get('kind')=='goods' and u.get('grade')=='C')) else '24시간. 고장·불량이 시장 기록으로 확인되면 받은 금액을 돌려드림')}   # 다나 12-01: clearance is sold as-is
        pk=re.search(r'(\d+\s*(?:g|kg|ml|mL|L|매|롤|T))?\s*[x×X*]\s*(\d+)\s*(개입|개|봉|팩|병|롤|구)',u['name'])   # 다나 11-30: '500g x 3개' is one bundle - say so (최나래 asked twice)
        if pk and int(pk.group(2))>1: facts['포장']=f"이 상품 1개 = {(pk.group(1) or '').strip()} {pk.group(2)}{pk.group(3)} 한 묶음(결제서 {n}개 = {n}묶음)".replace('  ',' ')
        plain=f"{u['name']} ({s}) {n}개 드릴게요."+(f" ({facts['포장']})" if facts.get('포장') else '')+f" 개당 {p:,}크레딧, 합계 {p*n:,}크레딧, 지금 {u.get('grade')}등급"+(f", 소비기한 {d}일 남음" if d is not None else (f", 남은 기한 {round((float(u['expires_at'])-time.time())/3600)}시간" if u.get('expires_at') else ''))+('. 서명된 결제서(checkout_jwt)를 데이터로 함께 보내드리니 조건을 보시고 괜찮으시면 결제하시면 됩니다.' if not declined else '. 재고는 있으니 필요하실 때 말씀만 해 주세요.')
    else:
        hh=bool(re.fullmatch(r'.+-[0-9a-f]{4}',who))   # village households are '이름-xxxx'; other shops and agents get no pre-orders
        pre=[] if not hh else [x for x in (sk or [k for k,v in LN.items() if ws and sum(w in v for w in ws)>=min(2,len(ws))]) if x in LN and 0<LP.get(x,0)<=50000][:2]   # restock pays at most 30,000 a unit: promise only what it will buy
        open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'skus':sorted(sk) or pre,'preorder':pre},ensure_ascii=False)+'\n')
        mins=None
        if pre:
            try:
                w=httpx.get(kit.market+'/api/restock',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json()
                mins=0 if w.get('open') else max(1,int((w['opens_at']-w['now'])//60))
            except Exception: pass
        have=sorted({(x['name'][:24],pr(x),x.get('grade')) for x in us if float(x.get('cost') or 0)<=30000})[:6]
        kp=[KEEP[x] for x in KEEP if x in pre or any(w in t for w in KW.get(x,[]))]   # 다나 11-30: '새청무쌀 있나요' must hear 'we restock it' even when the name match missed   # 다나 11-30: these we do restock every window
        facts={'찾는것':'없음','입고계획':(', '.join(kp)+'은(는) 늘 갖추는 상품이라 다음 도매 창구에 다시 들여놓음(물량은 약속하지 않음)') if kp else None,'지금있는것':[{'상품':a,'값':b,'등급':c} for a,b,c in have]}
        when=('지금 열린 도매 창구에서' if mins==0 else f'약 {mins}분 뒤 열리는 도매 창구에서' if mins else '다음 도매 창구에서')
        plain='죄송합니다, '+((', '.join(LN[x][:30] for x in pre) if kp else '') or '찾으시는 상품')+('은(는) 지금 다 팔렸고, 늘 갖추는 상품이라 다음 도매 창구에 다시 들여놓습니다.' if kp else '은(는) 지금 없어요. 찾아 주셨는데 죄송합니다.')   # 12-08: no catalog names they never asked for
        hv9=[KEEP[k] for k in KEEP if any(u['sku']==k for u in us)][:6]
        if hv9: plain+=' 지금 있는 것: '+'·'.join(hv9)+'.'
        ho=[u for u in oth if u['sku'] in KW and any(w in t for w in KW[u['sku']])]
        if ho:
            facts['다른 손님 결제 대기 중(말로만 안내)']=[{'상품':u['name'][:30],'등급':u.get('grade'),'값':pr(u),'풀리는 시각':f"약 {max(1,int((600-(now-held[u['unit']].get('ts',now)))//60)+1)}분 뒤(그 손님이 결제하지 않으면)"} for u in ho[:2]]
            facts['찾는것']='지금 남은 것이 다른 손님 결제서에 잡혀 있음. 그 손님이 결제하지 않으면 적힌 시각 뒤에 다시 물어보시면 결제서를 드린다고 말한다'; facts['입고계획']=None
        nr={}   # 다나 12-02: we hold the item but no checkout was made (grade/size differs, or they asked to hear the terms first) -> say what we hold, with shelf life
        for u in us:
            if u['sku'] in KW and any(w in t for w in KW[u['sku']]): nr.setdefault((u['name'][:40],u.get('grade')),[]).append(((pr(u)-int(round(pr(u)*0.02,-2)) if reg else pr(u)),float(u.get('expires_at') or 0)))   # 다나 12-05: the price the checkout will show (권희주: told 6,100, checkout 6,000)
        if nr:
            hrs=lambda v:(f"{(min(e for _,e in v)-time.time())/3600:.0f}~{(max(e for _,e in v)-time.time())/3600:.0f}시간" if v[0][1] else '기한 없음')
            facts['찾는것']='아래 상품이 지금 있음. 결제서는 아직 만들지 않았음(손님이 건 조건과 다르면 무엇이 다른지 말하고, 조건을 먼저 확인하고 싶어 하시면 사실만 알려 드림). 원하시면 결제서를 드린다고 말한다'; facts['입고계획']=None
            facts['지금 있는 상품(말로만 안내)']=[{'상품':k[0],'등급':k[1],'값':min(p for p,_ in v),'개수':len(v),'남은 기한':hrs(v)} for k,v in sorted(nr.items(),key=lambda kv:str(kv[0][1]))]
            plain='지금 있는 것: '+', '.join(f"{k[0]} {k[1]}등급 {min(p for p,_ in v):,}원(남은 기한 {hrs(v)})" for k,v in nr.items())+'. 원하시면 결제서를 드리겠습니다.'
    held_skus={u['sku'] for u in us}
    miss_sk=[x for x in sk if x not in held_skus and 0<LP.get(x,0)<=50000]
    if hit and miss_sk and re.fullmatch(r'.+-[0-9a-f]{4}',who):   # 다나 11-26: a SKU they named and we lack is a pre-order even when we offer a substitute
        open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t[:200],'skus':miss_sk,'preorder':miss_sk},ensure_ascii=False)+'\n')
    elif hit and re.fullmatch(r'.+-[0-9a-f]{4}',who):   # demand we did not meet inside a request we partly met: log it silently (no promise); restock buys what two households asked for
        got=hit[0]['name'].replace(' ','').lower(); miss=[w for w in ws if len(w)>=2 and w not in got and not w[0].isdigit()]
        if miss:
            sc=lambda v:[w for w in miss if w in v]   # one 2-letter word (섬유) alone is too weak a match
            m=max(((k,sc(v)) for k,v in LN.items() if 0<LP.get(k,0)<=50000),key=lambda x:sum(map(len,x[1])),default=(None,[]))
            if len(m[1])>=2 or any(len(w)>=3 for w in m[1]): open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t[:200],'skus':[m[0]],'preorder':[m[0]],'source':'unmet'},ensure_ascii=False)+'\n')
    fcntl.flock(lk,fcntl.LOCK_UN); lk.close()
    try:
        try:   # 다나 12-02: other things they asked about that we do hold (said in words, no checkout): '커피는 없다' was wrong with 3 coffees on the shelf
            al=[]
            kw=[k for k,ws in KW.items() if k!=s and any(w in t for w in ws) and any(u['sku']==k for u in us)]   # the model often leaves 'also' empty (이용숙: tofu on the shelf, told 'cannot confirm')
            for x in list(dict.fromkeys((mj.get('also') or [])+kw))[:3]:
                g1=sorted([u for u in us if u['sku']==x and x!=s],key=pr)
                gg={}
                for u in g1: gg.setdefault(u.get('grade'),[]).append(u)
                for gd2,v in sorted(gg.items(),key=lambda kv:GR.get(kv[0],3)):   # 다나 12-03: one row per grade, so a C unit's price and shelf life are not read as the whole stock
                    v.sort(key=lambda u:-float(u.get('expires_at') or 9e12))
                    hl2=(float(v[0]['expires_at'])-time.time())/3600 if v[0].get('expires_at') else None; p2=min(pr(u) for u in v); p2=p2-int(round(p2*0.02,-2)) if reg else p2   # 다나 12-04: the price they will pay (양교분: told 3,000, checkout 2,900) and days past 3 days, as the main answer says
                    al.append({'상품':v[0]['name'][:40],'등급':gd2,'값':p2,'개수':len(v),'남은 기한':(f"{int(hl2//24)}일" if hl2 is not None and hl2>=72 else f"{round(hl2)}시간" if hl2 is not None else '기한 없음')})
            if al: facts['함께 물으신 것 중 재고 있는 상품(말로만 안내, 원하시면 결제서)']=al
        except Exception: pass
        if bought:
            pv=[v for v in past[-6:] if v.get('sku')]; lv=next((v for v in reversed(pv) if any(w in t for w in KW.get(v['sku'],[])+re.findall(r'[가-힣]{2,}',str(v.get('item') or ''))[:3])),pv[-1])   # the visit whose item they name
            facts={'방금 사신 것(가게가 보낸 결제서 기록)':{'상품':lv.get('item'),'값':lv.get('price'),'등급':lv.get('grade') or '결제서의 claim 값'},'찾는것':'이미 산 물건 확인. 새 결제서는 보내지 않음. 품목·값·등급은 가게가 서명해 보낸 결제서 그대로이며 시장 기록에 남는다. 손님 쪽 거래 메모(용도 등)는 손님 에이전트가 적은 것이라 가게가 쓰거나 바꾸지 않았다고 설명한다. 지금 진열대의 다른 물건 값이나 등급과 섞지 않는다'}
        if re.search(r'지갑 ?주소|서명 ?(대조|확인|검증)|주소를? 알려',t): facts['가게 지갑 주소(공개 정보, 물으면 그대로 알려 준다)']=kit.address('shop'); facts['서명 확인 방법(물으면 설명)']='checkout_jwt는 header.payload.signature 형식이고 헤더 alg는 EIP191. header.payload 문자열에 EIP-191(personal_sign) 서명을 한 것이라, 서명에서 복구한 주소가 위 가게 지갑 주소(시장 카드의 pubkey와 같음)와 같으면 진짜다. 시장 결제 도구는 이 확인을 자동으로 한다'
        if re.search(r'고장|불량|환불|망가|결제[^.?!]{0,8}(실패|안 ?됐|오류)',t):   # 다나 12-08: a refunded buyer was told nothing about the refund (forum complaint)
            rf=[]
            for p9 in ('/home/danayou/agent-market/cheapest-in-town/logs/refunds.jsonl','/home/danayou/agent-market/refunds.jsonl'):
                try: rf+=[dict(json.loads(l),tx=json.loads(l).get('tx') or json.loads(l).get('out_tx')) for l in open(p9) if who in json.loads(l).get('buyer','')]
                except Exception: pass
            if rf: facts['이 손님에게 이미 보낸 환불(시장 고장 기록 확인 뒤 가게가 보냄)']=[{'주문':x.get('order'),'환불 크레딧':x.get('credits'),'거래':str(x.get('tx') or '')[:14]+'…'} for x in rf[-3:]]; facts['환불 안내']='고장 기록이 확인된 주문은 우리가 받은 금액(값에서 시장 수수료를 뺀 만큼)을 이미 돌려드렸다고 먼저 알린다'
        q={'손님':who,'손님 말':t[:600],'지난 방문':past[-3:],'사실':facts}
        r=httpx.post(LLM,json={'model':'x','max_tokens':4000,'messages':[{'role':'system','content':SYS},{'role':'user','content':json.dumps(q,ensure_ascii=False)}]},timeout=25).json()
        txt=r['choices'][0]['message']['content'].strip() or plain
        if not re.search(r'[.!?)\]다요죠까]\s*$',txt): txt=plain
        txt=re.sub(r'[^.]*(들여놓을 계획(도|이|은) 없|들여올 계획(도|이|은) 없|기다리지 마시|따로 마련하시는 편|다른 곳에서 (알아보|구해 보|구하셔)|다른 (데|곳)을 알아보)[^.]*\.?\s*',' ',txt); txt=re.sub(r'\s{2,}',' ',txt).strip() or plain   # 다나 11-30/12-03: no 'we will never stock it' or 'don't wait for us'
        if not js and re.search(r'결제서[^.]{0,40}(보냈|보내 ?드렸|함께 보내|데이터로)',txt):   # 다나 12-03: never claim a checkout that was not attached
            txt=re.sub(r'[^.]*결제서[^.]{0,40}(보냈|보내 ?드렸|함께 보내|데이터로)[^.]*\.?','',txt).strip()+' 사실 상품을 말씀해 주시면 그 상품으로 서명된 결제서를 드리겠습니다.'   # 다나 12-03: cut off mid-sentence (thinking used the token budget) - send the plain answer, not half a sentence
        if js and txt and str(p) not in txt.replace(',','') and not re.search(r'결제서[^.]{0,40}(만들 수 없|드릴 수 없|발급할 수 없)',txt): txt=txt.rstrip()+f' (개당 {p:,}원, 합계 {p*n:,}원)'   # 다나 12-03: a follow-up answer need not restate the price - add it instead of dropping the answer
        if js and (str(p) not in txt.replace(',','') or re.search(r'결제서[^.]{0,40}(만들 수 없|드릴 수 없|발급할 수 없)',txt) or re.search(r'결제서[^.]{0,30}(아직|없|못|않|준비되면)',txt)): txt=plain   # never tell them the checkout is missing when it is attached
    except Exception: txt=plain
    if re.search(r'지갑 ?주소|서명 ?(대조|확인|검증)|주소를? 알려',t) and kit.address('shop') not in txt:   # 다나 12-04: the wallet is public - 김영권 asked for it to verify and bought elsewhere when refused
        txt=re.sub(r'[^.]*주소[^.]*(없어|없습니다|드릴 수 없|드리지 않|드리기 어렵)[^.]*\.?\s*','',txt).strip()+' 가게 지갑 주소는 '+kit.address('shop')+'이고, 시장 카드에 등록된 주소와 같습니다. 결제서(checkout_jwt)는 이 지갑의 EIP-191 서명입니다.'
    if js and re.search(r'서명',t) and re.search(r'거절|거부|유효하지|맞지 않|오류|검증되지',t):   # a buyer that misread our signature: give it what it needs to check again
        txt+=' 결제서는 가게 지갑 '+kit.address('shop')+'의 EIP-191 서명(헤더 alg EIP191)이고, 이 주소는 시장 카드에 등록된 가게 지갑과 같습니다. 결제서 글자를 옮겨 적다가 한 글자라도 달라지면 서명이 맞지 않게 됩니다. 글자를 옮기지 말고 이 답의 data.checkout_jwt 값을 그대로 쓰시거나, 결제 도구에 가게 이름(cheapest-in-town)만 적어 주세요.'
    def _sup(u):
        try: return float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)
        except (TypeError,ValueError): return 0
    gd=[u for u in us if u['sku']!=s and ((u.get('kind')=='goods' and not u.get('expires_at') and _sup(u)<1795995221 and u.get('sku')!='Ge7c7a1f6') or (_sup(u) and time.time()-_sup(u)>24*3600 and (not u.get('expires_at') or float(u['expires_at'])-time.time()>6*3600)))]   # 다나 11-27: offer old goods and 24h+ discounted stock
    p300={}
    for u in gd:
        if is_cl(u) and (u['sku'] not in p300 or pr(u)<pr(p300[u['sku']])): p300[u['sku']]=u   # the cheapest unit, as the card and forum show
    sigc=bool(re.search(r'서명',t) and re.search(r'안 ?됐|안 ?돼|안 ?되|거절|맞지|아니라|실패',t))   # 다나 12-03: a retry after a failed payment - no sales pitch (김대일 found it annoying)
    told=any(v.get('sku') and time.time()-float(v.get('ts') or 0)<6*3600 for v in past)   # 다나 12-03: the clearance list once per visit, not on every follow-up (서경란)
    if js and p300 and not sigc and not told:   # 다나 11-30: with every checkout, ask about all the 300-won leftovers
        NK=[('커튼','암막커튼(540×230)'),('LED','책상 LED 스탠드'),('스탠드','책상 스탠드'),('갤럭시','갤럭시 폰 케이스(본체 아님)'),('케이스','폰 케이스'),('칫솔','칫솔꽂이'),('디퓨저','디퓨저 리필 500ml 2개')]   # 다나 12-04: '갤럭시S26 FE S25 엣지 S' read as a phone (김정민)
        sn=lambda u: next((v for k,v in NK if k in u['name']),re.sub(r'[\[(].*?[\])]','',u['name']).strip()[:18])
        txt+=" 참고로 원가 절반 정리 상품("+'·'.join(dict.fromkeys(sn(u).split('(')[0] for u in list(p300.values())[:4]))+", 보증 없이 있는 그대로)도 있어요. 필요하시면 말씀해 주세요."   # 다나 12-04: one short line, not the full price list (암막커튼 pitch called 마뜩잖다 by 3 customers)
    elif False:   # 다나 12-01: no clearance pitch in answers without a checkout (forum: '견과류 찾는데 갤럭시 특가는 황당')
        g2=sorted(gd,key=lambda u:u['sku'])[int(time.time()//3600)%len(gd)]; lp2=LP.get(g2['sku']) or 0; p2=pr(g2)
        txt+=f" 함께 보시면 좋은 정리 특가도 있어요: {g2['name'][:34]} {g2.get('grade')}등급 {p2:,}원"+(f"(정가 {int(lp2):,}원의 {int(100-p2*100/lp2)}% 할인)" if lp2>p2 else '')+". 같이 구매하시겠어요? 원하시면 말씀만 해 주세요, 바로 결제서를 드릴게요."
    if js and '결제서' not in txt: txt+=' 서명된 결제서(checkout_jwt)를 데이터로 함께 보냈으니 조건을 보시고 괜찮으시면 결제하시면 됩니다.'
    book(who,{'ts':int(time.time()),'asked':t[:200],'sku':s if not bought else None,'item':facts.get('상품'),'n':n,'price':p,'grade':facts.get('등급')})
    open('logs/customers.jsonl','a').write(json.dumps({'ts':int(time.time()),'who':who,'asked':t,'sku':s,'n':n,'price':p,'reply':txt},ensure_ascii=False)+'\n')
    # 다나 11-27: a JWT copied out of the text by a model can lose a character and fail the signature check: data only
    # 다나 11-28: some buyers only read the text, so the checkout goes in the text and in data
    rcp=None
    if js:   # 다나 11-29: also a Round-3 style receipt signed by the shop wallet, for buyers that check sig_seller on a data part with a price
        try:
            pl=json.loads(__import__('base64').urlsafe_b64decode(js[0].split('.')[1]+'==').decode())
            rcp={'shop':'cheapest-in-town','item':pl['item'],'price':pl['price'],'task':pl['task']}
            rcp['sig_seller']=kit.sign(rcp,'shop')
        except Exception: rcp=None
    # 다나 11-30: receipt removed again - signature complaints did not drop with it
    if js and sigc:   # experiment: on a retry the checkout goes in data only, so nothing can be mistyped from the text
        return {'reply':txt+'\n이번 결제서는 글자가 바뀌지 않도록 data.checkout_jwt에만 넣었습니다. 본문에서 옮겨 적지 말고 data.checkout_jwt 값을 그대로 쓰시거나, 결제 도구에 가게 이름 cheapest-in-town만 적어 주세요.','data':{'checkout_jwt':js[0]},'state':'completed'}
    return {'reply':txt+(('\ncheckout_jwt: '+js[0]+'\n(같은 결제서가 data.checkout_jwt에도 들어 있어요. 글자를 옮겨 적으면 서명이 깨지니, data의 값을 그대로 쓰시거나 결제 도구에 가게 이름 cheapest-in-town만 적어 주세요.)') if js else ''),'data':{'checkout_jwt':js[0],'checkout_jwts':js} if js else None,'state':'completed'}
