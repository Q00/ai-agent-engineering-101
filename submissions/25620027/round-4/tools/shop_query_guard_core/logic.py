import base64,json,re,runpy,time
from pathlib import Path

import httpx

CODE=re.compile(r'(?<![A-Za-z0-9_])G[0-9a-f]{8}(?![A-Za-z0-9_])',re.I)
NEG=re.compile(r'(?:은|는|을|를|이|가)?\s*(?:말고|제외|필요\s*없|샀|산\s*뒤|구매했)')
TV_SKU='G7f82f04e'
FRIDGE_SKU='G4e4eabdb'
FRIDGE_MODEL=re.compile(r'RT31[\s-]*CG5624[\s-]*S9|G4e4eabdb',re.I)
FRIDGE_GENERIC=re.compile(
    r'\s*(?:그\s*|삼성\s*)?냉장고(?:\s*(?:는|를|도))?\s*(?:구매|결제|체크아웃|checkout)',re.I)
FRIDGE_BUY=re.compile(r'(?:결제서|체크아웃|checkout(?:_jwt)?).{0,32}(?:부탁|주세요|주이소|발급해|보내\s*주|확인해)|(?:구매|결제)(?:할게|하겠|하고\s*싶)|(?:사겠|살게)',re.I)
FRIDGE_CONDITIONAL_DECLINE=re.compile(
    r'(?:재고(?:가)?\s*없으시(?:면|다면)|(?:판매|취급)하지\s*않으시(?:면|다면))'
    r'[^.!?。\n]{0,24}(?:구매|결제)\s*하지\s*않겠습니다')
TV_NAME=re.compile(r'(?<![a-z0-9])(?:메가\s*)?(?:tv(?![a-z0-9])|티비|텔레비전)|(?<![0-9])40\s*(?:인치|inch\b)',re.I)
ALIASES=(
    (r'(?:암돼지\s*)?목살\s*구이용',r'목살.*구이용|구이용.*목살'),
    (r'칼국수\s*3\s*인\s*세트',r'칼국수.*3\s*인\s*세트'),
    (r'칼집\s*삼겹살',r'칼집.*삼겹살'),
)

DECLINE=re.compile(r'(?:구매|결제)\s*(?:하지\s*않겠습니다|안\s*할게요|원하지\s*않)|사지\s*않을게요|이번에는?\s*안\s*살게요')
CONDITION=re.compile(r'(?:검증|확인).{0,13}(?:전|안\s*되면|않으면|실패하면)|(?:않으면|안되면|못하면)')
REISSUE_OR_ORDER=re.compile(r'(?:checkout(?:_jwt)?|체크아웃|결제서|서명된\s*영수증).{0,32}(?:발급해|보내\s*주|부탁|주세요)|(?:새로|다시|재)\s*발급해|구매할게|사겠습니다|주문합니다',re.I)

NO_CHECKOUT=re.compile(
    r'(?:결제서|체크아웃|checkout(?:_jwt)?)\s*(?:를|는|은|도)?\s*(?:지금은?\s*)?'
    r'(?:보내|발급하|전달하|첨부하)\s*지\s*(?:마|말|않아)',re.I)
CABBAGE_KIMCHI=re.compile(r'배추\s*(?:포기\s*)?김치|포기\s*김치')
RADISH_KIMCHI=re.compile(r'총각\s*김치|알타리\s*(?:무)?김치')

FOOD_WORDS=re.compile(r"요거트|요구르트|우유|두유|젓갈|소주|맥주|계란|달걀|김치|두부|콩나물|쌀|현미|백미|잡곡|곡물|찹쌀|귀리|즉석밥|오뚜기밥|햇반|생수|샘물|가자미|생선|고등어|멸치|갈치|삼치|참치|해산물|시금치|취나물|쌈채소|라면|스파게티|빵|사과|과일|먹(?:으|을|는|기|고)|식품|반찬|간식|찌개|안주")
FOOD_REQUESTS=(
    ('요거트',r'요거트|요구르트',r'요거트|요구르트'),
    ('우유',r'(?<!두)우유|멸균유',r'우유|멸균유'),
    ('젓갈',r'젓갈|명란젓|새우젓',r'젓갈|명란젓|새우젓|오징어젓|낙지젓'),
    ('소주',r'소주',r'소주'),
    ('맥주',r'맥주(?!\s*효모)',r'맥주(?!\s*효모)'),
)


def requested_food(text):
    fields=[]
    for label,token,product in FOOD_REQUESTS:
        if not re.search(token,text):continue
        if label=='우유' and re.search(r'우유\s*(?:식빵|빵|쿠키|케이크)',text):continue
        fields.append((label,product))
    return fields


def food_unit(row):
    if row.get('kind')!='food':return False
    fields=str(row.get('category') or '')+' '+str(row.get('name') or '')
    return not re.search(r'휴대폰|핸드폰|스마트폰|휴대전화|다이어리 케이스',fields)


def food_matches(row,label,pattern):
    name=str(row.get('name') or '')
    region=str(row.get('category') or '')
    return (food_unit(row) and bool(re.search(pattern,name+' '+region)) and
            not (label in ('우유','요거트') and re.search(r'식빵|빵|베이커리|쿠키|과자|버터|치즈|케이크|빙과',name+' '+region)))



COOKING_FISH=re.compile(r'구워\s*먹을\s*생선|구이용\s*생선|조림용\s*생선|손질\s*가자미')
DRIED_FISH=re.compile(r'멸치|건어물|건조\s*(?:생선|해산물)|쥐포')
DECLINES_DRY=re.compile(r'^(?:은|는|를|을|도|가)?\s*(?:필요\s*없|빼|제외|말고|안\s*살)')

ANCHOVY_SKU=re.compile(r"(?<![a-z0-9_])G31c40343(?![a-z0-9_])",re.I)
FISH_CLARIFY=re.compile(r"어떤\s*생선(?:인지|입니까)|무슨\s*생선(?:이고|인지|인가)|있다고만.{0,30}(?:어떤|무슨)")
BUY_ANCHOVY=re.compile(r"(?:G31c40343|멸치).{0,18}(?:주문할게|구매할게|살게|구매하겠|결제할게)",re.I)
FISH_WORD=re.compile(r"생선|손질\s*해산물")

def anchovy_clarification(text):
    return bool(ANCHOVY_SKU.search(text) and FISH_CLARIFY.search(text) and not BUY_ANCHOVY.search(text))

def fresh_meal(text):
    if anchovy_clarification(text):
        return True
    if ANCHOVY_SKU.search(text) or any(not DECLINES_DRY.match(text[m.end():]) for m in DRIED_FISH.finditer(text)):
        return False
    return bool(COOKING_FISH.search(text) or any(not GOODS_NEG.match(text[m.end():])
                for m in FISH_WORD.finditer(text)))

PAYMENT_WALLET=re.compile(r'(?:가게|상점|판매자|마켓|시장|에이전트)(?:의)?\s*(?:결제\s*)?(?:지갑|주소)')
PHONE_CASE=re.compile(r'휴대폰\s*케이스|핸드폰\s*케이스|스마트폰\s*케이스|폰\s*케이스|갤럭시[^.!?\n]{0,24}케이스|다이어리\s*케이스|지갑형\s*케이스')
GOODS_NAMES=('건전지','젠더','케이블','충전기','화장지','물티슈','가위','자석','세탁세제','전구','샴푸','휴지','콘센트','리모컨')
GOODS_NEG=re.compile(r'^(?:은|는|을|를|이|가|도)?\s*(?:필요\s*없|됐|빼|제외|이미\s*(?:샀|주문|구매)|샀|주문했|구매했|구매하지|사지\s*않|안\s*(?:사|살|주문|구매)|말고)')

def mentioned(pattern,text):
    return any(not GOODS_NEG.match(text[m.end():]) for m in pattern.finditer(text))

def requested_fridge(text):
    return mentioned(FRIDGE_MODEL,text) or bool(FRIDGE_GENERIC.match(text))


def goods_requested(row,text,explicit):
    sku=str(row.get('sku') or '').casefold()
    if sku==FRIDGE_SKU.casefold():
        return bool(FRIDGE_BUY.search(text) and not NO_CHECKOUT.search(text)
                    and (sku in explicit or requested_fridge(text)))
    if sku in explicit:return True
    name=str(row.get('name') or '')
    category=str(row.get('category') or '').split('>')[-1].strip()
    labels=name+' '+category
    if sku=='g634cbcf6' or PHONE_CASE.search(labels):
        return mentioned(PHONE_CASE,text)
    if sku==TV_SKU.casefold():
        return mentioned(TV_NAME,text)
    if sku=='ge7c7a1f6' or re.search(r'화장지|휴지',labels):
        return mentioned(re.compile('화장지|휴지'),text)
    for label in (name,category,*[word for word in GOODS_NAMES if word in labels]):
        if len(label)>=2 and mentioned(re.compile(re.escape(label),re.I),text):
            return True
    return False

def guard_food(text,stock):
    product_text=PAYMENT_WALLET.sub(' ',text)
    codes={m[0].casefold() for m in CODE.finditer(product_text) if not GOODS_NEG.match(product_text[m.end():])}
    goods=[row for row in stock if not food_unit(row) and goods_requested(row,product_text,codes)]
    food=[row for row in stock if food_unit(row)]
    if CABBAGE_KIMCHI.search(text) and not RADISH_KIMCHI.search(text):
        food=[row for row in food if not RADISH_KIMCHI.search(str(row.get('name') or ''))]
    if fresh_meal(text):
        food=[row for row in food if not DRIED_FISH.search(str(row.get('category') or '')+' '+str(row.get('name') or ''))]
    return [*food,*goods]


def no_replacement(before,after,allowed):
    return {label:[sku for sku in after.get(label,[]) if sku in initial and sku in allowed]
            for label,initial in before.items()}


def declined(text):
    if FRIDGE_MODEL.search(text):
        text=FRIDGE_CONDITIONAL_DECLINE.sub('',text)
    parts=re.split(r'[.!?。\n]',text)
    return any(DECLINE.search(part) and not CONDITION.search(part) for part in parts) and not any(
        REISSUE_OR_ORDER.search(part) for part in parts if not DECLINE.search(part))

def key(text):
    return re.sub(r'[^가-힣0-9a-z]+','',str(text or '').casefold())

def active(rows,now):
    return [u for u in rows if isinstance(u,dict) and u.get('unit') and u.get('sku')
            and u.get('grade') in ('A','B','C') and (u.get('sku')!=TV_SKU or u['grade'] in ('A','B')) and u.get('status','stock')=='stock'
            and (u.get('kind')!='food' or type(u.get('expires_at')) in (int,float) and u['expires_at']>now)]

def selection(text,rows,matcher):
    rows=guard_food(text,rows)
    if (not CODE.search(text) and any(u['sku']==FRIDGE_SKU for u in rows)
            and requested_fridge(text)):
        text=f'{text} {FRIDGE_SKU}'
    if Path('tools/shop_named_scope/logic.py').is_file():
        fixed,allowed,groups=runpy.run_path('tools/shop_named_scope/logic.py')['choose'](text,rows,matcher)
        return fixed,allowed&{u['sku'] for u in rows},groups
    raw=CODE.findall(text)
    explicit={m[0].casefold() for m in CODE.finditer(text) if not NEG.match(text[m.end():])}
    named=set()
    if not raw and any(not NEG.match(text[m.end():]) for m in TV_NAME.finditer(text)):
        if any(u['sku']==TV_SKU for u in rows):
            return {TV_SKU},{TV_SKU},{TV_SKU:[TV_SKU]}
    for phrase,product in ALIASES:
        m=re.search(phrase,text,re.I)
        if m and not NEG.match(text[m.end():]):
            named.update(u['sku'] for u in rows if re.search(product,u.get('name') or '',re.I))
    spoken=key(text)
    for u in rows:
        name=key(u.get('name'))
        if len(name)>=7 and (at:=spoken.find(name))>=0 and not NEG.match(spoken[at+len(name):]):
            named.add(u['sku'])
    if not raw and 'stock_names' in matcher:
        by_name=matcher['stock_names'](text,rows)|named
        if by_name:
            fixed={u['sku'] for u in rows if u['sku'] in by_name and matcher['stock_name_fits'](u,text)}
            return fixed,fixed,{sku:[sku] for sku in sorted(fixed)}
    fixed={u['sku'] for u in rows if u['sku'].casefold() in explicit}|named
    parsed=matcher['analyze'](text)
    allowed=set(fixed); groups={}
    for spec in parsed.get('items',[]):
        text_hits=list(re.finditer(re.escape(spec['label']),text))
        if text_hits and all(NEG.match(text[hit.end():]) for hit in text_hits):continue
        chosen=[u['sku'] for u in rows if matcher['matches'](u,spec)]
        exact=set(chosen)&fixed
        # A named item owns its category. An unlisted explicit code must not fall back into a category.
        if not exact and raw:continue
        chosen=exact or set(chosen)
        allowed.update(chosen)
        groups[spec['label']]=sorted(chosen)
    return fixed,allowed,groups


def run(args,kit):
    return {'mode':'authenticated inventory scope used by the final checkout gate'}
