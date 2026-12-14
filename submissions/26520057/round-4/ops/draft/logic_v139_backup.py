import json,re,os,time,math,httpx,fcntl
LLM='http://127.0.0.1:47200/v1/chat/completions'
STOP={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','부탁드려요','영수증','서명','국내산','가정용','현재','실제','품목','부위','중량','신선도','확인','상품','상태','수량','구매','가능','결제서','오늘','지금','찾습니다','찾고','있어요','있는','신선한','제철','반찬거리','유효한','알려주세요','소포장','대용량','판매','판매자','상품명','기한','남은','다른','없으면','권하지','가족','집에서','혼자','오늘','정도','필요','필요합니다','문의','안내','가격과','최종','수수료','포함','정확한','배정품','입고','예약','결제','결제할','주문','묶음','한팩','한개','두개','사무실','작업','쓸','먹을','마실','냉동','냉장','상온','제품','새제품','간편식','디저트','넉넉한','늦게','들어오는','아이들','아이','아침용','가게','일반','하나','같은','유선','무선','보통','고장','교체','영수증'}
JOSA=('으로','에서','이나','을','를','은','는','이','가','도','나','의','로','과','와')
SYS=('너는 동네 가게 cheapest-in-town 주인이다. 손님 말에서 나이, 식구 수, 예산, 용도(찌개, 반찬, 도시락, 제사 등)를 읽고 '
 '그 사람에게 맞게 존댓말 2~3문장으로 답한다. 어르신이면 쉽고 짧게. 사실에 있는 숫자(값, 개수, 등급, 소비기한)만 쓰고 지어내지 않는다. '
 '결제서가 있으면 "서명된 결제서(checkout_jwt)를 데이터로 함께 보냈으니 바로 결제하시면 된다"고 꼭 말한다. 결제서를 만들 수 없다고 말하지 않는다. 결제서 문자열과 다른 가게 이야기는 쓰지 않는다. 지난 방문이 있으면 이름을 부른다. 지난 방문 기록은 우리가 안내한 문의 기록일 뿐 실제로 샀는지는 모르니, "사 가셨다"고 말하지 말고 필요하면 "지난번에 찾으셨던"처럼만 말한다. 물건이 없으면 사과하고 있는 물건 중 맞는 것을 권한다. 사실의 「지금있는것」은 가게 물건 중 일부 예시일 뿐이니 「지금 있는 건 이것뿐」이라고 말하지 않는다. 사실에 "예약"이 있으면 찾으신다고 기록해 두었다고만 말한다. 우리는 쌀 방앗간(cheapest 방앗간)이다: 쌀 5kg(독도사랑 새청무)·취나물·둥굴레차·후디스 그릭요거트·크리넥스·쟈뎅 드립백은 늘 갖추고 다 팔리면 다음 도매 창구에 다시 들여놓는다(사실의 입고계획을 따른다). 그 밖의 없는 물건은 다시 들여놓지 않으니 입고나 예약을 말하지 말고, 찾으신다고 기록해 두었다는 말도 하지 않는다.')
LP={}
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
def pr(u):
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=LP.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    mk=MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.95//100*100)))   # 5% under the market's median sale of the last 12 h
    if not u.get('expires_at') and u.get('kind')=='goods' and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795640000:   # clearance is for the old goods only (bought before 11-26 06:00), never fresh restocks   # 다나 11-26: goods pay storage 0.5%/h (12% of cost a day) and cannot be thrown away: clear at 40% of cost, still 3+ days of storage
        if time.time()>1795659148: return 300   # 다나 11-26: unsold after 6 h -> the lowest price that still settles (fee check), as good as free
        return int(math.ceil((c*0.4+210)/0.99/100)*100)
    # 다나 11-27: clear the old shelf near cost. 다나 11-30: not for new restocks of our best sellers - those keep a margin
    if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221: p=min(p,int(math.ceil((c*1.02+210)/0.99/100)*100))
    try:   # 다나 11-27: on the shelf 24 h+ without selling -> 60% of cost (stock left at the end is worth nothing)
        if time.time()-float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or time.time())>24*3600: p=min(p,int(math.ceil((c*0.6+210)/0.99/100)*100))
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
            LN.update({x['sku']:str(x.get('name') or '') for x in cat if isinstance(x,dict) and x.get('sku')})
        except Exception: pass
    os.makedirs('customers',exist_ok=True); lk=open('customers/_held.lock','a'); fcntl.flock(lk,fcntl.LOCK_EX)   # two customers at once must never get the same unit (unit_in_stock)
    try: held=json.load(open('customers/_held.json'))
    except Exception: held={}
    now=time.time(); held={k:v for k,v in held.items() if now-v.get('ts',0)<600}
    us=[u for u in us if u['unit'] not in held or held[u['unit']].get('who')==who]
    sk={'G'+x[1:].lower() for x in re.findall(r'(?i)G[0-9a-f]{8}',t)}
    ws=[]
    for w in re.findall(r'[가-힣]{2,}',t):
        for j in JOSA:
            if w.endswith(j) and len(w)-len(j)>=2: w=w[:-len(j)]; break
        if w not in STOP: ws.append(w)
    ws=ws+[w for w in ('쌀','배','무','파','귤','김') if re.search('(?<![가-힣])'+w+'(?![가-힣])',t)]
    ws=ws+[x.replace(' ','').lower() for x in re.findall(r'\d+\s*(?:kg|g|ml|l|구|개입|팩|봉)',t,re.I)]   # sizes break ties: 쌀 5kg is the 5kg rice, not 햇반
    neg=[]   # '24팩 우유는 제외', '20구 이상은 제외', '대용량 말고': never offer what the customer ruled out
    for c in re.split(r'[,.?!()\n]',t):
        if re.search(r'제외|말고|빼고|원하지 않|찾지 않|필요 없|필요없|권하지 않|추천하지 않|안 권|이미 샀|얼마 전에 샀|전에 샀으니',c):
            c=re.split(r'제외|말고|빼고|원하지 않|찾지 않|필요 없|필요없|권하지 않|추천하지 않|안 권|이미 샀|얼마 전에 샀|전에 샀으니',c)[0]
            sz=[x.replace(' ','').lower() for x in re.findall(r'\d+\s*(?:kg|g|ml|l|구|개입|팩|봉)',c,re.I)]
            neg+=sz or [re.sub(r'(은|는|이|가|을|를|도)$','',w) for w in re.findall(r'[가-힣]{2,}',c)[-1:] if w not in STOP]
            if any('컵' in w for w in re.findall(r'[가-힣]{2,}',c)): neg.append('소컵'); neg.append('컵')   # 컵라면 ruled out: names say 소컵/컵, not 컵라면
    if neg:
        def ruled_out(name):
            nm=name.replace(' ','').lower()
            for x in neg:
                m=re.match(r'(\d+)(개입|팩|봉|개|입)$',x)
                if (m and re.search(r'(?<!\d)'+m.group(1)+r'(개입|팩|봉|개|입)',nm)) or (not m and x in nm): return True   # 24팩 = 24개 = 24입
            return False
        us=[u for u in us if not ruled_out(u['name'])]
        ws=[w for w in ws if w not in neg]
    hit=[u for u in us if u['sku'] in sk] if sk else sorted([u for u in us if any(w in u['name'].replace(' ','').lower() for w in ws if not w[0].isdigit())],key=lambda u:-sum(w in u['name'].replace(' ','').lower() for w in ws))   # a size alone (500ml) never picks an item; it only breaks ties   # most matching words first; a named SKU we lack is a pre-order, never a different item
    if not sk:   # 다나 11-27: a named SKU we lack gets no substitute checkout (only words); otherwise the model picks from the shelf
        shelf={}
        for u in us:
            g0=shelf.get(u['sku'])
            if not g0 or {'A':0,'B':1,'C':2}.get(u.get('grade'),3)<{'A':0,'B':1,'C':2}.get(g0[0].get('grade'),3): shelf[u['sku']]=[u]+(g0 or [])
            else: g0.append(u)
        lines=[]
        for k,g0 in shelf.items():
            u0=g0[0]; hl=(float(u0['expires_at'])-time.time())/3600 if u0.get('expires_at') else None
            lines.append(f"{k} | {u0['name'][:40]} | {u0.get('grade')}등급 | {pr(u0):,}원 | {len(g0)}개 | "+(f"{hl:.0f}시간 남음" if hl is not None else '기한 없음'))
        try:
            ask=('너는 가게 점원이다. 손님 말을 읽고 아래 진열대에서 손님이 실제로 원하는 상품만 고른다. '
                 '종류가 다른 것(두부를 찾는데 두부과자, 청소기를 찾는데 과자)은 고르지 않는다. 손님이 제외하거나 원하지 않는다고 한 것(용량·묶음 포함)은 고르지 않는다. '
                 '손님이 사지 않겠다고 했으면 고르지 않는다. 손님이 말한 품목과 다른 종류는 절대 고르지 않는다(고기·소주를 찾는데 커피, 세제를 찾는데 커피, 생선을 찾는데 시금치는 안 된다). 대체품은 손님이 찾은 품목과 같은 용도로 쓸 수 있을 때만 고른다(국수→메밀소바, 보리차→둥굴레차는 된다). 손님이 소포장·소량·낱개·몇 개만 원하면 10개 이상 묶음(24팩, 30구, 200개입 등)은 고르지 않는다. 같은 종류의 비슷한 대체품은 손님이 대체품을 거절하지 않았을 때만 1개 고른다. '
                 '손님이 여러 품목을 찾으면, 그중 진열대에 실제로 있는 품목 하나를 고르고 개수를 적는다(없는 품목 때문에 있는 품목을 놓치지 않는다). 진열대에 있는 SKU만 쓴다. JSON 한 줄로만 답한다: {"pick": "SKU 또는 null", "n": 개수}')
            r=httpx.post(LLM,json={'model':'x','max_tokens':80,'messages':[{'role':'system','content':ask},{'role':'user','content':'손님 말: '+t[:700]+'\n\n진열대:\n'+'\n'.join(lines[:80])}]},timeout=20).json()
            out=r['choices'][0]['message']['content']; mj=json.loads(out[out.index('{'):out.rindex('}')+1])
            ps=mj.get('pick'); hit=[u for u in us if u['sku']==ps] if ps in shelf else []
            pass   # 다나 11-27: the count comes only from the customer's own words, never from the model
        except Exception: pass   # model down: keep the rule-based pick
        if hit:   # 다나 11-29: hard guard - the pick must match the customer's words or the same kind (no coffee for sneakers)
            KIND={'국수':['소바','칼국수','면','우동','스파게티','파스타'],'면':['소바','칼국수','우동','스파게티','라면'],'차':['둥굴레','녹차','허브차','티백'],
                  '과자':['스틱','칩','땅콩','과자','에이스','약과','옛날과자'],'간식':['스틱','칩','땅콩','과자','에이스','요거트','빵','케이크'],'라면':['라면','짬뽕','우동'],
                  '커피':['커피','드립백'],'생선':['가자미','고등어','오징어','조기','명란'],'고기':['삼겹','돼지','족발','한돈','목살','앞다리','닭가슴'],'돼지':['삼겹','족발','한돈','목살','앞다리'],
                  '채소':['부추','시금치','쌈채소','양배추','양파','콩나물','샐러드'],'나물':['취나물','시금치','콩나물','미역줄기'],'과일':['사과','감귤','귤','배'],
                  '요거트':['요거트','요플레'],'우유':['우유'],'두유':['두유'],'쌀':['쌀','현미','햅쌀'],'잡곡':['현미','보리','쌀'],'휴지':['크리넥스','티슈'],'티슈':['크리넥스','티슈'],
                  '반찬':['취나물','미역줄기','새우젓','두루치기','김치','장조림','족발'],'젓갈':['새우젓','명란'],'즉석':['볶음밥','햇반','떡볶이','마라탕','어묵바','닭가슴살볼','칼국수','라면'],
                  '간편식':['볶음밥','햇반','떡볶이','마라탕','어묵바','닭가슴살볼','칼국수','라면'],'두부':['두부'],'계란':['계란','달걀','유정란'],'달걀':['계란','달걀','유정란'],
                  '생수':['생수','샘물','워터'],'물':['생수','샘물'],'세제':['세제'],'세탁망':['세탁망'],'청소':['청소포','물걸레'],'된장':['된장'],'김치':['김치']}
            nm0=hit[0]['name'].replace(' ','')
            words=[w for w in re.findall(r'[가-힣]{1,}',t) if len(w)>=1]
            ok=any(w in nm0 for w in ws if len(w)>=2) or any(any(x in nm0 for x in KIND[k]) for k in KIND if (re.search('(?<![가-힣])'+k+'(?![가-힣])',t) if len(k)==1 else k in t))   # 1-char kinds (차/면/물) only as a word
            if not ok: hit=[]
            # 다나 11-29: customer wants a single pack -> never a multi-pack checkout (오인숙 tofu 5팩 x3)
            if hit and re.search(r'낱개|한\s*(팩|모)|1\s*(팩|모)|소포장',t) and '1팩' not in nm0 and re.search(r'(?<![\d.])([2-9]|\d{2,})\s*(팩|입|개입|봉|롤|구)',nm0): hit=[]

    if not hit and re.search(r'중량|기한|등급|가격|보증|용량|원산지|구성|몇 ?개|몇 ?g',t) and not re.search(r'찾|필요|있나요|있습니까|있소|있을까',t):   # 다나 11-27: a follow-up about the item we just offered (중량? 기한?) keeps that item if it is still on the shelf
        for v in reversed(book(who)[-3:]):
            ls=v.get('sku'); nm=(v.get('item') or '')
            if ls and any(x for x in re.findall(r'[가-힣]{2,}',nm) if x in t and x not in STOP):
                hit=[u for u in us if u['sku']==ls]
                if hit: break
    if not sk and re.search(r'구매하지 않|사지 않|결제하지 않|안 살|안 사겠|구매 안|다음에 살',t) and not re.search(r'전에는|전까지|확인 후|확인되면|맞으면|아니면|않으면|서명|checkout|결제서|거부|거절',t): declined=True   # '확인 전에는 결제하지 않겠다' is a condition, not a no   # they just said no: no checkout, only words
    declined=locals().get('declined',False)
    if not hit and not sk and not declined and re.search(r'사겠|살게|살께|구매하겠|그걸로|그것으로|결제서[^.]{0,10}(준비|부탁|주세요|보내|발급)',t) and not re.search(r'안 ?살|안 ?사|사지 않|아니면',t) and not re.search(r'있나요|있습니까|있을까|있으면|재고|찾',t):   # 다나 11-30: a new inquiry ('김 있나요? 결제서 부탁') is not 'I'll take the last one'   # 다나 11-28: 'I'll take it, send the checkout' -> the item we just offered
        named=[w for w in ws if len(w)>=2 and not w[0].isdigit()]
        for v in reversed(book(who)[-3:]):
            nm=(v.get('item') or '')
            if v.get('sku') and (not named or any(w in nm for w in named)):   # if they name an item, it must be that item
                hit=[u for u in us if u['sku']==v['sku']]
                if hit: break
    if not hit and not sk and re.search(r'(서명|결제서|checkout|jwt).{0,40}(확인|검증|유효|맞지|맞는지|일치|등록|거절|거부|오류)',t,re.I):   # 다나 11-27: a question about the checkout we just sent: keep that item and send it again
        for v in reversed(book(who)[-3:]):
            if v.get('sku'):
                hit=[u for u in us if u['sku']==v['sku']]
                if hit: break
    if declined and not hit:   # keep talking about the item they just declined (it is still on the shelf)
        for v in reversed(book(who)[-3:]):
            if v.get('sku'):
                hit=[u for u in us if u['sku']==v['sku']]
                if hit: break
    # 다나 11-29: single-pack ask -> no multi-pack checkout on ANY path (buy-intent/follow-up used to bring the 5팩 tofu back)
    if hit and not sk and re.search(r'낱개|한\s*(팩|모)|1\s*(팩|모)|소포장',t) and '1팩' not in hit[0]['name'].replace(' ','') and re.search(r'(?<![\d.])([2-9]|\d{2,})\s*(팩|입|개입|봉|롤|구)',hit[0]['name'].replace(' ','')): hit=[]
    past=book(who); js=[]; s=None; n=0; p=0
    if hit:
        s=hit[0]['sku']; g=sorted([u for u in hit if u['sku']==s],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-float(u.get('expires_at') or 9e12)))
        gn=set(re.findall(r'([ABC])\s*등급\S{0,3}\s*(?:은|는)?\s*(?:사지 않|안 사|안 살|제외|말고|빼고|싫|피하)',t)); gw=[x for x in re.findall(r'([ABC])\s*등급(?!\s*이상)',t) if x not in gn]; g=[u for u in g if u.get('grade') not in gn] or g; g=[u for u in g if u.get('grade') in gw] or g   # 다나 11-30: the grade the customer names (the forum lists rice by grade)
        if re.search(r'제일 싼|가장 싼|싼 걸로|저렴한 걸로',t): g=sorted(g,key=pr)
        p=pr(g[0])
        if any(v.get('sku') for v in past): p-=int(round(p*0.02,-2))
        K={'한':1,'두':2,'세':3,'네':4,'다섯':5}; m=re.search(r'(?<![×xX*\d])([1-5]|한|두|세|네|다섯)\s*(개|팩|봉|박스|포대|단|판)(?!입|구)(?![\d가-힣]*\))',re.sub(r'\d+(\.\d+)?\s*(g|kg|ml|l|L|m|mm|cm)\s*[x×X*]?\s*\d+\s*(개|팩|봉|입|롤)','',t))   # 다나 11-30: '500g 3개' is a product size, not a quantity
        n=min((int(m.group(1)) if m.group(1).isdigit() else K[m.group(1)]) if m else 1,len(g))
        b=re.search(r'예산\D*([\d,]+)',t); bud=int(b.group(1).replace(',','')) if b else 0
        if bud: n=max(1,min(n,bud//p))
        for u in (g[:n] if not declined else []):   # they said no: answer about the item, send no checkout
            k=u['unit']+'-'+str(int(time.time()*1000))
            js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u.get('grade') or 'C','warranty_hours':24},'shop')); held[u['unit']]={'who':who,'ts':now}
        json.dump(held,open('customers/_held.json','w'))
        u=g[0]; d=int((float(u.get('expires_at') or 0)-time.time())//86400) if u.get('expires_at') else None
        facts={'상품':u['name'],'SKU':s,'개수':n,'개당':p,'합계':p*n,'등급':u.get('grade'),'소비기한_일':d,'예산':bud or None,'단골덤':p<pr(g[0]),'결제서':('가게 지갑으로 서명한 결제서를 이 답과 함께 data.checkout_jwt로 보냄 (지금 바로 결제 가능)' if not declined else '손님이 이번엔 사지 않겠다고 해서 결제서는 보내지 않음 (재고는 있음)'),'보증':'24시간. 고장·불량이 시장 기록으로 확인되면 받은 금액을 돌려드림'}
        plain=f"{u['name']} ({s}) {n}개 드릴게요. 개당 {p:,}크레딧, 합계 {p*n:,}크레딧, 지금 {u.get('grade')}등급"+(f", 소비기한 {d}일 남음" if d is not None else '')+('. 서명된 결제서(checkout_jwt)를 데이터로 함께 보내드리니 바로 결제하시면 됩니다.' if not declined else '. 재고는 있으니 필요하실 때 말씀만 해 주세요.')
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
        KEEP={'G08f8a849':'쌀 5kg','G159be1f8':'취나물','G0746760c':'둥굴레차','G5e1cf31d':'후디스 그릭요거트','Ge7c7a1f6':'크리넥스','G0458707b':'쟈뎅 드립백'}; kp=[KEEP[x] for x in pre if x in KEEP]   # 다나 11-30: these we do restock every window
        facts={'찾는것':'없음','입고계획':(', '.join(kp)+'은(는) 늘 갖추는 상품이라 다음 도매 창구에 다시 들여놓음(물량은 약속하지 않음)') if kp else '없음(다시 들여놓지 않음)','지금있는것':[{'상품':a,'값':b,'등급':c} for a,b,c in have]}
        when=('지금 열린 도매 창구에서' if mins==0 else f'약 {mins}분 뒤 열리는 도매 창구에서' if mins else '다음 도매 창구에서')
        plain='죄송합니다, '+', '.join(LN[x][:30] for x in pre)+('은(는) 지금 다 팔렸고, 늘 갖추는 상품이라 다음 도매 창구에 다시 들여놓습니다.' if kp else '은(는) 지금 없고, 다시 들여놓을 계획도 없습니다. 다른 가게를 확인해 보세요.')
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
        q={'손님':who,'손님 말':t[:600],'지난 방문':past[-3:],'사실':facts}
        r=httpx.post(LLM,json={'model':'x','max_tokens':1500,'messages':[{'role':'system','content':SYS},{'role':'user','content':json.dumps(q,ensure_ascii=False)}]},timeout=25).json()
        txt=r['choices'][0]['message']['content'].strip() or plain
        if js and (str(p) not in txt.replace(',','') or any(x in txt for x in ('만들 수 없','드릴 수 없','발급할 수 없')) or re.search(r'결제서[^.]{0,30}(아직|없|못|않|준비되면)',txt)): txt=plain   # never tell them the checkout is missing when it is attached
    except Exception: txt=plain
    if js and re.search(r'서명',t) and re.search(r'거절|거부|유효하지|맞지 않|오류|검증되지',t):   # a buyer that misread our signature: give it what it needs to check again
        txt+=' 결제서는 가게 지갑 '+kit.address('shop')+'의 EIP-191 서명(헤더 alg EIP191)이고, 이 주소는 시장 카드에 등록된 가게 지갑과 같습니다. 다시 확인해 주세요.'
    def _sup(u):
        try: return float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)
        except (TypeError,ValueError): return 0
    gd=[u for u in us if u['sku']!=s and ((u.get('kind')=='goods' and not u.get('expires_at') and _sup(u)<1795640000) or (_sup(u) and time.time()-_sup(u)>24*3600 and (not u.get('expires_at') or float(u['expires_at'])-time.time()>6*3600)))]   # 다나 11-27: offer old goods and 24h+ discounted stock
    if gd and not re.search(r'구매하지 않|사지 않|결제하지 않|안 살|안 사겠',t):   # 다나 11-26: offer one clearance item in every answer and ask
        g2=sorted(gd,key=lambda u:u['sku'])[int(time.time()//3600)%len(gd)]; lp2=LP.get(g2['sku']) or 0; p2=pr(g2)
        txt+=f" 함께 보시면 좋은 정리 특가도 있어요: {g2['name'][:34]} {g2.get('grade')}등급 {p2:,}원"+(f"(정가 {int(lp2):,}원의 {int(100-p2*100/lp2)}% 할인)" if lp2>p2 else '')+". 같이 구매하시겠어요? 원하시면 말씀만 해 주세요, 바로 결제서를 드릴게요."
    if js and '결제서' not in txt: txt+=' 서명된 결제서(checkout_jwt)를 데이터로 함께 보냈으니 바로 결제하시면 됩니다.'
    book(who,{'ts':int(time.time()),'asked':t[:200],'sku':s,'item':facts.get('상품'),'n':n,'price':p})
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
    return {'reply':txt+(('\ncheckout_jwt: '+js[0]+'\n(같은 결제서가 data.checkout_jwt에도 들어 있어요. 가능하면 data의 값을 그대로 쓰세요.)') if js else ''),'data':{'checkout_jwt':js[0],'checkout_jwts':js} if js else None,'state':'completed'}
