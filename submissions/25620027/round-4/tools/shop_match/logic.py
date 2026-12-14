import hashlib,re,runpy
from functools import lru_cache
from pathlib import Path

DIGEST='922c8bf606f00d574205c556b03c5717de20ad69b8df9d92ac434a0322175651'
GRAIN_MIX=re.compile(r'커피\s*믹스|믹스\s*커피|맥심.*(?:모카골드|화이트골드)')
FRESH=re.compile(r'신선(?:한)?\s*(?:채소|야채)')
EGG_BUDGET=re.compile(r'(?:계란|달걀)\s*(?:값|예산)\s*([^,.;。]+)')
AMOUNT=re.compile(r'([\d,]+|[일이삼사오육칠팔구]?[만천백](?:\s*[일이삼사오육칠팔구]?[천백십])*)\s*원')
KIMCHI_MAIN=re.compile(r'(?:총각|알타리|배추|포기)\s*김치\s*(\d{1,4}(?:\.\d{1,2})?)\s*(kg|g)(?![a-z])',re.I)
OPTIONAL_PACK=re.compile(r'(?:보다\s*)?작은\s*포장(?:이|도|은|는)?\s*(?:있으면|있다면)|소포장(?:이|도)?\s*(?:있으면|있다면)')
REQUIRED_PACK=re.compile(r'(?:kg|g)\s*(?:이하|미만)\s*만|(?:작은\s*포장|소포장)(?:으로|만)\s*(?:만|주세요|가능|필요)|(?:kg|g)(?:는|은)?\s*너무\s*커')
PACK_CAP=re.compile(r'(?<![\d.])(\d{1,4}(?:\.\d{1,2})?)\s*(kg|g)\s*(이하|미만)\s*만',re.I)
NUMBER=dict(zip('일이삼사오육칠팔구',range(1,10)))
UNIT={'만':10000,'천':1000,'백':100,'십':10}

WORD=re.compile(r'[가-힣a-z][가-힣a-z0-9]{1,}',re.I)
GENERIC=set('식품 신선 신선한 야채 채소 나물 반찬 김치 과일 제철 국내산 국산 유기농 무농약 소포장 소량 냉장 냉동 부패주의 판매 상품 가격 실제 재고 소비기한 유통기한 등급 지금 남은 상태 가족 밥상 최고 추천 선물 인증 냉채 모듬 세트 제품'.split())
FOOD_NAMES=('취나물','콩나물','시금치','쌈채소','부추','두부','순두부','총각김치','알타리김치','배추김치','포기김치','깍두기','오이소박이')
NEGATIVE=re.compile(r'\s*(?:은|는|이|가|을|를)?\s*(?:말고|제외|필요\s*없|이미\s*샀|됐|안\s*사|안\s*삽|사지\s*않)')
SUFFIX=r'(?=$|[^가-힣a-z0-9]|(?:이나|이랑|하고|으로|에서|랑|은|는|이|가|을|를|과|와|도|만|부터|까지|나|로)(?=$|[^가-힣a-z0-9]))'

@lru_cache(maxsize=512)
def name_pattern(word):
    return re.compile(r'(?<![가-힣a-z0-9])'+re.escape(word)+SUFFIX,re.I)

def name_hits(text,words):
    for word in words:
        if word in GENERIC:continue
        for match in name_pattern(word).finditer(text):
            if not NEGATIVE.match(text[match.end():]):
                yield match.start(),match.end(),word

def stock_names(text,rows):
    all_hits={}
    seen=set()
    for row in rows:
        sku=row.get('sku')
        if not sku or sku in seen:continue
        seen.add(sku)
        name=str(row.get('name') or '').casefold()
        words=set(WORD.findall(name))|{word for word in FOOD_NAMES if word in name}
        # Manufacturer labels and quantities alone do not identify a product.
        hits=set(name_hits(text,words))
        if hits:all_hits[sku]=hits
    spans={span[:2] for hits in all_hits.values() for span in hits}
    longest={a for a in spans if not any(a!=b and b[0]<=a[0] and a[1]<=b[1] for b in spans)}
    return {sku for sku,hits in all_hits.items() if any(hit[:2] in longest for hit in hits)}

def stock_name_fits(row,text):
    if not REQUIRED_PACK.search(text):return True
    cap=PACK_CAP.search(text)
    if not cap:return False
    grams=round(float(cap[1])*(1000 if cap[2].lower()=='kg' else 1))
    return 0<(pack_size(row) or 0)<=grams-(1 if cap[3]=='미만' else 0)

@lru_cache(maxsize=1)
def predecessor():
    p=Path('tools/.deprecated/shop_match@9/logic.py')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:raise ValueError('unapproved specific-food matcher')
    return runpy.run_path(str(p))

def value(raw):
    raw=raw.replace(',','').replace(' ','')
    if raw.isdecimal():return int(raw)
    return sum(NUMBER.get(n,1)*UNIT[u] for n,u in re.findall(r'([일이삼사오육칠팔구]?)([만천백십])',raw))

def kimchi_pack(text):
    main=KIMCHI_MAIN.search(text)
    if main and OPTIONAL_PACK.search(text) and not REQUIRED_PACK.search(text):
        return [float(main[1]),main[2].lower()]
    return None

def detail(parsed,text):
    items=[]
    main_pack=kimchi_pack(text)
    cap=PACK_CAP.search(text)
    cap_grams=round(float(cap[1])*(1000 if cap[2].lower()=='kg' else 1)) if cap else None
    for req in parsed['items']:
        item=dict(req)
        if item['label']=='반찬' and item.get('named')=='감태':item['label']='감태'
        if item['label']=='김치' and cap_grams is not None:
            item.update(small=True,measure=None,pack_cap=(cap_grams,cap[3]=='미만'))
        if item['label']=='김치' and main_pack:
            item.update(small=False,measure=main_pack)
        if item['label']=='커피' and GRAIN_MIX.search(text):item['mix_only']=True
        if item['label']=='채소':
            explicit={word for _,_,word in name_hits(text,FOOD_NAMES[:5])}
            if explicit:item['explicit_vegetables']=sorted(explicit)
            if FRESH.search(text):item.update(fresh_only=True,prepared=False)
        if item['label']=='계란' and (clause:=EGG_BUDGET.search(text)) and (amount:=AMOUNT.search(clause[1])):
            item['budget']=value(amount[1])
        items.append(item)
    return {**parsed,'items':items}

def analyze(text):return detail(predecessor()['analyze'](text),str(text or ''))

def is_named_vegetable(row,item):
    name=str(row.get('name') or '')
    return any(word in name for word in item.get('explicit_vegetables',()))

def specified(row,item):
    if item.get('explicit_vegetables'):return is_named_vegetable(row,item)
    if item.get('mix_only'):return bool(GRAIN_MIX.search(row.get('name','')))
    if item.get('fresh_only'):return str(row.get('category','')).split('>')[-1].startswith('신선야채')
    return True

def matches(row,item):
    if is_named_vegetable(row,item):return row.get('kind')=='food'
    return specified(row,item) and predecessor()['matches'](row,item)
def pick(units,item,household):
    base=predecessor()
    rows=[u for u in units if specified(u,item)]
    if item.get('explicit_vegetables'):
        # Keep the request's quantity and package controls while relaxing only the catalog leaf.
        item={**item,'leaf':'.*','fresh_only':False}
        if len(item['explicit_vegetables'])>1:
            item['prepared']=True
    if cap:=item.get('pack_cap'):
        amount,strict=cap
        rows=[u for u in rows if 0<(base['pack_size'](u) or 0)<=amount-(1 if strict else 0)]
        item={**item,'small':False}
    return base['pick'](rows,item,household)
# c134-today: the matcher reads any '오늘' as "must last until 23:59 today" (shop_match@2 hours()).
# Allow-list only (12/08 review): the deadline is dropped ONLY when every '오늘' in the turn asks whether stock exists
# ('오늘 있습니까', '오늘 실제 재고 있나요', '오늘 살 수 있는 생선 있나요').  Everything else keeps the live deadline:
# a use word or another time word anywhere, an expiry demand ('기한 짧은 건 안 돼요', '오늘까지 괜찮은', '상하면'),
# or any other '오늘' ('오늘은 안 살게요', '오늘 써야').
TODAY_STOCK=re.compile(r'오늘\s*(?:은|도)?\s*(?:[가-힣A-Za-z0-9·]+\s+){0,2}?(?:실제로?\s*|바로\s*|지금\s*)?'
                       r'(?:재고|판매\s*가능|살\s*수\s*있|있(?:나요|어요|습니까|습니다|소|을까요|는지|으면|는|으세요|나|니))')
TODAY_USE=re.compile(r'먹|대접|드시|드실|드셔|쓸|써|씁|쓰려|쓰는|사용|요리|조리|끓|굽|구워|구울|무치|무칠|마시|마실|필요|'
                     r'반찬|식사|차릴|모임|파티|제사|도시락|밥상|올릴|올려|넣을|넣어|찌개|국거리|나물용|조림|손질|해치|안주|메뉴')
TODAY_DEADLINE=re.compile(r'(?<!남은 )(?<!남은)(?<!소비)(?<!유통)기한|기한[^.?!\n]{0,8}(?:짧|길|넉넉|충분|이상|넘|안\s*돼|괜찮)|넉넉|여유|상하|신선한\s*걸|괜찮은\s*걸|오늘\s*(?:까지|중|안|내로)')
# c134 v3 (E6): any period or keeping word anywhere in the turn keeps the live value - parse cannot read these,
# so the live 'today 23:59' is the only expiry guard the customer gets.
TODAY_OTHER=re.compile(r'내일|모레|주말|저녁|점심|아침|밤|새벽|오전|오후|낮|(?<!\d)\d{1,2}\s*시(?!간)|\d{1,2}:\d{2}|'
                       r'이틀|사흘|나흘|닷새|며칠|열흘|보름|일주일|주일|한\s*주|[이다]음\s*주|이번\s*주|[월화수목금토일]요일|'
                       r'한\s*달|달\s*(?:안|동안|간)|오래|두고|보관|냉동|냉장|기간|(?<![\d.])\d{1,3}\s*일(?!\s*등급)')
def today_deadline(now):
    from datetime import datetime,timedelta,timezone
    kst=timezone(timedelta(hours=9))
    t=datetime.fromtimestamp(now,kst)
    return (t.replace(hour=23,minute=59,second=0,microsecond=0)-t).total_seconds()/3600
def today_is_stock_question(text):
    # every '오늘' starts a stock question, and the words it spans carry no use or expiry wording
    for at in [i for i in range(len(text)) if text.startswith('오늘',i)]:
        m=TODAY_STOCK.match(text,at)
        if not m or TODAY_USE.search(m.group(0)) or TODAY_DEADLINE.search(m.group(0)[2:]):
            return False
    # c134 v3: up to the end of the turn ('오늘 고등어 있어요? 손님 오시면 대접할 거예요.')
    if any(TODAY_USE.search(text[at:]) for at in [i for i in range(len(text)) if text.startswith('오늘',i)]):
        return False
    # anywhere in the turn: an expiry demand ('기한 짧은 건 안 돼요', '상하면'); asking to be told the remaining days is not one
    return not TODAY_DEADLINE.search(text)
def parse(*a):
    parsed=predecessor()['parse'](*a)
    try:
        text=str(a[0].get('text') or '');now=a[3]
        if (isinstance(parsed,dict) and type(parsed.get('need_hours')) in (int,float) and type(now) in (int,float)
                and '오늘' in text and not TODAY_OTHER.search(text) and today_is_stock_question(text)
                and abs(parsed['need_hours']-today_deadline(now))<1e-6):
            return {**parsed,'need_hours':None}
    except (AttributeError,IndexError,TypeError,ValueError,OverflowError,OSError):
        pass
    return parsed
def pack_size(*a):return predecessor()['pack_size'](*a)
def small_pack(*a):return predecessor()['small_pack'](*a)
RULES=predecessor()['RULES'] if Path('tools/.deprecated/shop_match@9/logic.py').exists() else ()
def run(args,kit):return analyze(args.get('text')) if args.get('op')=='analyze' else predecessor()['run'](args,kit)
